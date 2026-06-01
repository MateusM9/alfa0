from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from database.database import Database
from utils.ia_analise import IAAnalise
from utils.historico import HistoricoManager
import hashlib
from datetime import datetime
import os

app = Flask(__name__, 
            template_folder='templates',
            static_folder='static')
app.secret_key = 'sua_chave_secreta_aqui_mude_isso'

db = Database()
ia = IAAnalise()
historico = HistoricoManager(db)

# Rota de Login
@app.route('/')
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        usuario = request.form['usuario']
        senha = request.form['senha']
        
        resultado = db.verificar_login(usuario, senha)
        
        if resultado:
            session['user_id'] = resultado[0]
            session['user_nome'] = resultado[1]
            session['user_nivel'] = resultado[3]
            return redirect(url_for('dashboard'))
        else:
            return render_template('login.html', erro='Usuário ou senha inválidos')
    
    return render_template('login.html')

# Rota de Logout
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# Dashboard Principal
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # Buscar alertas da IA
    alertas = ia.gerar_relatorio_completo()
    
    # Estatísticas gerais
    cursor = db.get_cursor()
    cursor.execute("SELECT COUNT(*) FROM medicamentos")
    total_medicamentos = cursor.fetchone()[0]
    
    cursor.execute("SELECT SUM(quantidade) FROM lotes")
    total_itens = cursor.fetchone()[0] or 0
    
    cursor.execute("SELECT COUNT(*) FROM lotes WHERE quantidade <= quantidade_minima AND quantidade > 0")
    estoque_baixo = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM lotes WHERE quantidade = 0")
    zerados = cursor.fetchone()[0]
    
    return render_template('dashboard.html', 
                         nome=session['user_nome'],
                         nivel=session['user_nivel'],
                         alertas=alertas,
                         total_medicamentos=total_medicamentos,
                         total_itens=total_itens,
                         estoque_baixo=estoque_baixo,
                         zerados=zerados)

# Listar Medicamentos
@app.route('/medicamentos')
def medicamentos():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    cursor = db.get_cursor()
    # Buscar todos os medicamentos
    cursor.execute('''
        SELECT id, codigo_barras, nome, fabricante, categoria, localizacao
        FROM medicamentos 
        ORDER BY nome
    ''')
    medicamentos = cursor.fetchall()
    
    # Buscar todos os lotes
    cursor.execute('''
        SELECT id, medicamento_id, lote, quantidade, quantidade_minima, data_validade
        FROM lotes
        ORDER BY medicamento_id, data_validade
    ''')
    lotes = cursor.fetchall()
    
    return render_template('medicamentos.html', 
                         medicamentos=medicamentos,
                         lotes=lotes,
                         nome=session['user_nome'])

# API para buscar lotes de um medicamento
@app.route('/api/lotes/<int:medicamento_id>')
def api_lotes(medicamento_id):
    if 'user_id' not in session:
        return jsonify({'erro': 'Não autorizado'}), 401
    
    cursor = db.get_cursor()
    cursor.execute('''
        SELECT id, lote, quantidade, data_validade, quantidade_minima
        FROM lotes 
        WHERE medicamento_id = ?
        ORDER BY data_validade
    ''', (medicamento_id,))
    
    lotes = cursor.fetchall()
    
    return jsonify([{
        'id': l[0],
        'lote': l[1],
        'quantidade': l[2],
        'validade': l[3],
        'minimo': l[4]
    } for l in lotes])

# Rota de Cadastro (aceita GET e POST)
@app.route('/cadastrar', methods=['GET', 'POST'])
def cadastrar():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        try:
            cursor = db.get_cursor()
            conn = db.get_connection()
            
            # 1. Inserir o medicamento
            cursor.execute('''
                INSERT INTO medicamentos (
                    codigo_barras, nome, principio_ativo, fabricante, 
                    categoria, localizacao
                ) VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                request.form.get('codigo', ''),
                request.form['nome'],
                request.form.get('principio', ''),
                request.form.get('fabricante', ''),
                request.form.get('categoria', ''),
                request.form.get('localizacao', '')
            ))
            
            medicamento_id = cursor.lastrowid
            
            # Registrar histórico do medicamento
            dados_med = {
                'codigo_barras': request.form.get('codigo', ''),
                'nome': request.form['nome'],
                'principio_ativo': request.form.get('principio', ''),
                'fabricante': request.form.get('fabricante', ''),
                'categoria': request.form.get('categoria', ''),
                'localizacao': request.form.get('localizacao', '')
            }
            historico.registrar('medicamentos', medicamento_id, 'INSERT', 
                              dados_novos=dados_med, usuario_id=session['user_id'])
            
            # 2. Inserir os lotes
            lote_count = 0
            for key, value in request.form.items():
                if key.startswith('lote_numero_'):
                    index = key.split('_')[2]
                    
                    lote_numero = request.form.get(f'lote_numero_{index}')
                    validade = request.form.get(f'lote_validade_{index}')
                    quantidade = int(request.form.get(f'lote_quantidade_{index}', 0))
                    minimo = int(request.form.get(f'lote_minimo_{index}', 10))
                    preco_compra = float(request.form.get(f'lote_preco_compra_{index}', 0) or 0)
                    preco_venda = float(request.form.get(f'lote_preco_venda_{index}', 0) or 0)
                    
                    cursor.execute('''
                        INSERT INTO lotes (
                            medicamento_id, lote, quantidade, quantidade_minima,
                            data_validade, preco_compra, preco_venda
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ''', (medicamento_id, lote_numero, quantidade, minimo, validade, preco_compra, preco_venda))
                    
                    lote_id = cursor.lastrowid
                    
                    # Registrar histórico do lote
                    dados_lote = {
                        'medicamento_id': medicamento_id,
                        'lote': lote_numero,
                        'quantidade': quantidade,
                        'quantidade_minima': minimo,
                        'data_validade': validade,
                        'preco_compra': preco_compra,
                        'preco_venda': preco_venda
                    }
                    historico.registrar('lotes', lote_id, 'INSERT', 
                                      dados_novos=dados_lote, usuario_id=session['user_id'])
                    
                    if quantidade > 0:
                        cursor.execute('''
                            INSERT INTO movimentacoes (lote_id, medicamento_id, tipo, quantidade, usuario_id, observacao)
                            VALUES (?, ?, 'entrada', ?, ?, 'Entrada inicial do lote')
                        ''', (lote_id, medicamento_id, quantidade, session['user_id']))
                        
                        mov_id = cursor.lastrowid
                        dados_mov = {
                            'lote_id': lote_id,
                            'medicamento_id': medicamento_id,
                            'tipo': 'entrada',
                            'quantidade': quantidade,
                            'observacao': 'Entrada inicial do lote'
                        }
                        historico.registrar('movimentacoes', mov_id, 'MOVIMENTACAO', 
                                          dados_novos=dados_mov, usuario_id=session['user_id'])
                    
                    lote_count += 1
            
            conn.commit()
            
            # Mensagem de sucesso
            if lote_count > 1:
                mensagem = f'Medicamento cadastrado com {lote_count} lotes com sucesso!'
            else:
                mensagem = 'Medicamento cadastrado com sucesso!'
            
            return render_template('cadastrar_medicamento.html', 
                                 nome=session['user_nome'],
                                 sucesso=mensagem)
            
        except Exception as e:
            return render_template('cadastrar_medicamento.html', 
                                 nome=session['user_nome'],
                                 erro=str(e))
    
    # GET - mostra o formulário
    return render_template('cadastrar_medicamento.html', nome=session['user_nome'])

# Adicionar lote a um medicamento existente
@app.route('/adicionar_lote/<int:medicamento_id>', methods=['GET', 'POST'])
def adicionar_lote(medicamento_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    cursor = db.get_cursor()
    
    if request.method == 'POST':
        try:
            lote_numero = request.form['lote_numero']
            validade = request.form['validade']
            quantidade = int(request.form['quantidade'])
            minimo = int(request.form.get('minimo', 10))
            preco_compra = float(request.form.get('preco_compra', 0) or 0)
            preco_venda = float(request.form.get('preco_venda', 0) or 0)
            
            cursor.execute('''
                INSERT INTO lotes (medicamento_id, lote, quantidade, quantidade_minima,
                                   data_validade, preco_compra, preco_venda)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (medicamento_id, lote_numero, quantidade, minimo, validade, preco_compra, preco_venda))
            
            lote_id = cursor.lastrowid
            
            # Registrar histórico do lote
            dados_lote = {
                'medicamento_id': medicamento_id,
                'lote': lote_numero,
                'quantidade': quantidade,
                'quantidade_minima': minimo,
                'data_validade': validade,
                'preco_compra': preco_compra,
                'preco_venda': preco_venda
            }
            historico.registrar('lotes', lote_id, 'INSERT', 
                              dados_novos=dados_lote, usuario_id=session['user_id'])
            
            if quantidade > 0:
                cursor.execute('''
                    INSERT INTO movimentacoes (lote_id, medicamento_id, tipo, quantidade, usuario_id, observacao)
                    VALUES (?, ?, 'entrada', ?, ?, 'Adição de novo lote')
                ''', (lote_id, medicamento_id, quantidade, session['user_id']))
                
                mov_id = cursor.lastrowid
                dados_mov = {
                    'lote_id': lote_id,
                    'medicamento_id': medicamento_id,
                    'tipo': 'entrada',
                    'quantidade': quantidade,
                    'observacao': 'Adição de novo lote'
                }
                historico.registrar('movimentacoes', mov_id, 'MOVIMENTACAO', 
                                  dados_novos=dados_mov, usuario_id=session['user_id'])
            
            db.get_connection().commit()
            return redirect(url_for('medicamentos'))
            
        except Exception as e:
            return render_template('adicionar_lote.html', 
                                 medicamento_id=medicamento_id,
                                 erro=str(e),
                                 nome=session['user_nome'])
    
    # Buscar nome do medicamento
    cursor.execute("SELECT nome FROM medicamentos WHERE id = ?", (medicamento_id,))
    medicamento = cursor.fetchone()
    
    return render_template('adicionar_lote.html', 
                         medicamento_id=medicamento_id,
                         medicamento_nome=medicamento[0] if medicamento else 'Desconhecido',
                         nome=session['user_nome'])

# Movimentações
@app.route('/movimentacoes', methods=['GET', 'POST'])
def movimentacoes():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        try:
            lote_id = request.form['lote_id']
            tipo = request.form['tipo']
            quantidade = int(request.form['quantidade'])
            observacao = request.form.get('observacao', '')
            
            cursor = db.get_cursor()
            
            # Buscar dados antes da alteração
            cursor.execute("SELECT * FROM lotes WHERE id = ?", (lote_id,))
            lote_antes = cursor.fetchone()
            
            cursor.execute("SELECT medicamento_id, quantidade FROM lotes WHERE id = ?", (lote_id,))
            lote = cursor.fetchone()
            
            if not lote:
                return jsonify({'erro': 'Lote não encontrado'}), 400
            
            medicamento_id = lote[0]
            quantidade_atual = lote[1]
            
            if tipo == 'saida' and quantidade > quantidade_atual:
                return jsonify({'erro': f'Quantidade insuficiente no lote. Disponível: {quantidade_atual}'}), 400
            
            # Registrar movimentação
            cursor.execute('''
                INSERT INTO movimentacoes (lote_id, medicamento_id, tipo, quantidade, usuario_id, observacao)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (lote_id, medicamento_id, tipo, quantidade, session['user_id'], observacao))
            
            mov_id = cursor.lastrowid
            
            # Registrar histórico da movimentação
            dados_mov = {
                'lote_id': lote_id,
                'medicamento_id': medicamento_id,
                'tipo': tipo,
                'quantidade': quantidade,
                'observacao': observacao
            }
            historico.registrar('movimentacoes', mov_id, 'MOVIMENTACAO', 
                              dados_novos=dados_mov, usuario_id=session['user_id'])
            
            # Atualizar estoque do lote
            if tipo == 'entrada':
                cursor.execute('UPDATE lotes SET quantidade = quantidade + ? WHERE id = ?', (quantidade, lote_id))
            else:
                cursor.execute('UPDATE lotes SET quantidade = quantidade - ? WHERE id = ?', (quantidade, lote_id))
            
            # Registrar histórico da atualização do lote
            cursor.execute("SELECT * FROM lotes WHERE id = ?", (lote_id,))
            lote_depois = cursor.fetchone()
            
            dados_lote_antes = dict(lote_antes) if lote_antes else None
            dados_lote_depois = dict(lote_depois) if lote_depois else None
            
            historico.registrar('lotes', lote_id, 'UPDATE', 
                              dados_anteriores=dados_lote_antes,
                              dados_novos=dados_lote_depois,
                              usuario_id=session['user_id'])
            
            db.get_connection().commit()
            return jsonify({'sucesso': True})
            
        except Exception as e:
            return jsonify({'erro': str(e)}), 400
    
    # Buscar medicamentos para o select
    cursor = db.get_cursor()
    cursor.execute("SELECT id, nome FROM medicamentos ORDER BY nome")
    medicamentos = cursor.fetchall()
    
    # Buscar últimas movimentações
    cursor.execute('''
        SELECT m.nome, l.lote, mov.tipo, mov.quantidade, mov.data_movimentacao, u.nome, mov.observacao
        FROM movimentacoes mov
        JOIN medicamentos m ON mov.medicamento_id = m.id
        JOIN lotes l ON mov.lote_id = l.id
        JOIN usuarios u ON mov.usuario_id = u.id
        ORDER BY mov.data_movimentacao DESC
        LIMIT 50
    ''')
    movimentacoes = cursor.fetchall()
    
    return render_template('movimentacoes.html', 
                         medicamentos=medicamentos,
                         movimentacoes=movimentacoes,
                         nome=session['user_nome'])

# API para buscar lotes de um medicamento (para o select)
@app.route('/api/medicamento_lotes/<int:medicamento_id>')
def api_medicamento_lotes(medicamento_id):
    if 'user_id' not in session:
        return jsonify({'erro': 'Não autorizado'}), 401
    
    cursor = db.get_cursor()
    cursor.execute('''
        SELECT id, lote, quantidade, data_validade 
        FROM lotes 
        WHERE medicamento_id = ? AND quantidade > 0
        ORDER BY data_validade
    ''', (medicamento_id,))
    
    lotes = cursor.fetchall()
    
    return jsonify([{
        'id': l[0],
        'lote': l[1],
        'quantidade': l[2],
        'validade': l[3]
    } for l in lotes])

# Movimentar lote específico
@app.route('/movimentar_lote/<int:lote_id>', methods=['GET', 'POST'])
def movimentar_lote(lote_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    cursor = db.get_cursor()
    
    if request.method == 'POST':
        try:
            tipo = request.form['tipo']
            quantidade = int(request.form['quantidade'])
            observacao = request.form.get('observacao', '')
            
            # Buscar dados antes
            cursor.execute("SELECT * FROM lotes WHERE id = ?", (lote_id,))
            lote_antes = cursor.fetchone()
            
            cursor.execute("SELECT medicamento_id, quantidade FROM lotes WHERE id = ?", (lote_id,))
            lote = cursor.fetchone()
            
            if not lote:
                return render_template('movimentar_lote.html', erro='Lote não encontrado')
            
            medicamento_id = lote[0]
            quantidade_atual = lote[1]
            
            if tipo == 'saida' and quantidade > quantidade_atual:
                return render_template('movimentar_lote.html', 
                                     lote_id=lote_id,
                                     erro=f'Quantidade insuficiente. Disponível: {quantidade_atual}',
                                     nome=session['user_nome'])
            
            # Registrar movimentação
            cursor.execute('''
                INSERT INTO movimentacoes (lote_id, medicamento_id, tipo, quantidade, usuario_id, observacao)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (lote_id, medicamento_id, tipo, quantidade, session['user_id'], observacao))
            
            mov_id = cursor.lastrowid
            
            # Registrar histórico da movimentação
            dados_mov = {
                'lote_id': lote_id,
                'medicamento_id': medicamento_id,
                'tipo': tipo,
                'quantidade': quantidade,
                'observacao': observacao
            }
            historico.registrar('movimentacoes', mov_id, 'MOVIMENTACAO', 
                              dados_novos=dados_mov, usuario_id=session['user_id'])
            
            # Atualizar estoque do lote
            if tipo == 'entrada':
                cursor.execute('UPDATE lotes SET quantidade = quantidade + ? WHERE id = ?', (quantidade, lote_id))
            else:
                cursor.execute('UPDATE lotes SET quantidade = quantidade - ? WHERE id = ?', (quantidade, lote_id))
            
            # Registrar histórico da atualização do lote
            cursor.execute("SELECT * FROM lotes WHERE id = ?", (lote_id,))
            lote_depois = cursor.fetchone()
            
            dados_lote_antes = dict(lote_antes) if lote_antes else None
            dados_lote_depois = dict(lote_depois) if lote_depois else None
            
            historico.registrar('lotes', lote_id, 'UPDATE', 
                              dados_anteriores=dados_lote_antes,
                              dados_novos=dados_lote_depois,
                              usuario_id=session['user_id'])
            
            db.get_connection().commit()
            return redirect(url_for('medicamentos'))
            
        except Exception as e:
            return render_template('movimentar_lote.html', 
                                 lote_id=lote_id,
                                 erro=str(e),
                                 nome=session['user_nome'])
    
    # GET - mostrar formulário
    cursor.execute('''
        SELECT l.id, l.lote, l.quantidade, l.data_validade, m.nome, m.id
        FROM lotes l
        JOIN medicamentos m ON l.medicamento_id = m.id
        WHERE l.id = ?
    ''', (lote_id,))
    
    lote = cursor.fetchone()
    
    if not lote:
        return "Lote não encontrado", 404
    
    return render_template('movimentar_lote.html',
                         lote_id=lote_id,
                         lote=lote,
                         nome=session['user_nome'])

# =============================================
# RELATÓRIOS IA - PÁGINA PRINCIPAL
# =============================================
@app.route('/relatorios_ia')
def relatorios_ia():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    return render_template('relatorios_ia.html', nome=session['user_nome'])

# =============================================
# API PARA RELATÓRIOS DA IA - DADOS
# =============================================
@app.route('/api/relatorios/dados')
def api_relatorios_dados():
    if 'user_id' not in session:
        return jsonify({'erro': 'Não autorizado'}), 401
    
    cursor = db.get_cursor()
    
    # Total de medicamentos
    cursor.execute("SELECT COUNT(*) FROM medicamentos")
    total_medicamentos = cursor.fetchone()[0]
    
    # Total em estoque
    cursor.execute("SELECT SUM(quantidade) FROM lotes")
    total_estoque = cursor.fetchone()[0] or 0
    
    # Total de movimentações nos últimos 30 dias
    cursor.execute("SELECT COUNT(*) FROM movimentacoes WHERE data_movimentacao > date('now', '-30 days')")
    total_movimentacoes = cursor.fetchone()[0]
    
    # Dados por categoria
    cursor.execute('''
        SELECT categoria, COUNT(*) as total 
        FROM medicamentos 
        GROUP BY categoria
    ''')
    categorias = [{'nome': c[0] or 'Sem categoria', 'total': c[1]} for c in cursor.fetchall()]
    
    # Movimentações mensais
    cursor.execute('''
        SELECT strftime('%Y-%m', data_movimentacao) as mes,
               SUM(CASE WHEN tipo = 'entrada' THEN quantidade ELSE 0 END) as entradas,
               SUM(CASE WHEN tipo = 'saida' THEN quantidade ELSE 0 END) as saidas
        FROM movimentacoes
        GROUP BY mes
        ORDER BY mes DESC
        LIMIT 6
    ''')
    movimentos = [{'mes': m[0], 'entradas': m[1] or 0, 'saidas': m[2] or 0} for m in cursor.fetchall()]
    movimentos.reverse()
    
    # Top 10 medicamentos mais vendidos
    cursor.execute('''
        SELECT m.nome, SUM(mov.quantidade) as total
        FROM movimentacoes mov
        JOIN medicamentos m ON mov.medicamento_id = m.id
        WHERE mov.tipo = 'saida'
        GROUP BY m.id
        ORDER BY total DESC
        LIMIT 10
    ''')
    top_medicamentos = [{'nome': t[0], 'total': t[1]} for t in cursor.fetchall()]
    
    # Alertas da IA
    alertas = ia.gerar_relatorio_completo()
    
    # Converter alertas para formato serializável
    alertas_formatado = {
        'vencidos': [{'nome': a[1], 'lote': a[4], 'validade': a[2]} for a in alertas['vencidos']],
        'vencendo': [{'nome': a[1], 'lote': a[4], 'validade': a[2]} for a in alertas['vencendo']],
        'estoque_baixo': [{'nome': a[1], 'lote': a[4], 'quantidade': a[2], 'minimo': a[3]} for a in alertas['estoque_baixo']],
        'zerados': [{'nome': a[1], 'lote': a[3]} for a in alertas['zerados']]
    }
    
    # Movimento lento
    movimento_lento = [{'nome': m[1], 'lote': m[3], 'quantidade': m[2]} for m in alertas['movimento_lento']]
    
    # Saída acima da média
    saida_acima_media = [{'nome': s[1], 'lote': s[2], 'total': s[3], 'estoque': s[4]} for s in alertas['saida_acima_media']]
    
    # Previsões
    previsoes = alertas['previsao_reposicao']
    
    return jsonify({
        'total_medicamentos': total_medicamentos,
        'total_estoque': total_estoque,
        'total_movimentacoes': total_movimentacoes,
        'categorias': categorias,
        'movimentos': movimentos,
        'top_medicamentos': top_medicamentos,
        'alertas': alertas_formatado,
        'movimento_lento': movimento_lento,
        'saida_acima_media': saida_acima_media,
        'previsoes': previsoes
    })

# =============================================
# MEDICAMENTOS COM HISTÓRICO COMPLETO
# =============================================
@app.route('/medicamentos_historico')
def medicamentos_historico():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    cursor = db.get_cursor()
    
    # Buscar todos os medicamentos
    cursor.execute('''
        SELECT id, codigo_barras, nome, fabricante, categoria, localizacao
        FROM medicamentos 
        ORDER BY nome
    ''')
    medicamentos = cursor.fetchall()
    
    # Buscar todos os lotes
    cursor.execute('''
        SELECT id, medicamento_id, lote, quantidade, quantidade_minima, data_validade, preco_venda
        FROM lotes
        ORDER BY medicamento_id, data_validade
    ''')
    lotes = cursor.fetchall()
    
    # Buscar todas as movimentações com nome do usuário
    cursor.execute('''
        SELECT m.id, m.lote_id, m.tipo, m.quantidade, m.data_movimentacao, m.observacao, u.nome as usuario_nome
        FROM movimentacoes m
        LEFT JOIN usuarios u ON m.usuario_id = u.id
        ORDER BY m.data_movimentacao DESC
    ''')
    movimentacoes = cursor.fetchall()
    
    # Buscar todo o histórico com nome do usuário
    cursor.execute('''
        SELECT h.*, u.nome as usuario_nome
        FROM historico h
        LEFT JOIN usuarios u ON h.usuario_id = u.id
        ORDER BY h.data_hora DESC
    ''')
    historico_registros = cursor.fetchall()
    
    # Calcular total de itens em estoque
    cursor.execute("SELECT SUM(quantidade) FROM lotes")
    total_itens = cursor.fetchone()[0] or 0
    
    return render_template('medicamentos_com_historico.html',
                         nome=session['user_nome'],
                         medicamentos=medicamentos,
                         lotes=lotes,
                         movimentacoes=movimentacoes,
                         historico=historico_registros,
                         total_itens=total_itens)

# Histórico Geral
@app.route('/historico')
def historico_page():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    cursor = db.get_cursor()
    cursor.execute('''
        SELECT h.*, u.nome as usuario_nome
        FROM historico h
        LEFT JOIN usuarios u ON h.usuario_id = u.id
        ORDER BY h.data_hora DESC
        LIMIT 100
    ''')
    historico_registros = cursor.fetchall()
    
    return render_template('historico.html', 
                         historico=historico_registros,
                         nome=session['user_nome'])

# =============================================
# TABELA DE HISTÓRICO DE MEDICAMENTOS
# =============================================
@app.route('/tabela_historico')
def tabela_historico():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    cursor = db.get_cursor()
    
    # Buscar histórico completo com informações de medicamentos e lotes
    cursor.execute('''
        SELECT 
            h.id,
            h.tabela,
            h.registro_id,
            h.acao,
            h.dados_anteriores,
            h.dados_novos,
            h.usuario_id,
            h.data_hora,
            m.nome as medicamento_nome,
            l.lote as lote_numero,
            u.nome as usuario_nome
        FROM historico h
        LEFT JOIN usuarios u ON h.usuario_id = u.id
        LEFT JOIN lotes l ON h.tabela = 'lotes' AND h.registro_id = l.id
        LEFT JOIN medicamentos m ON (h.tabela = 'medicamentos' AND h.registro_id = m.id)
                                 OR (h.tabela = 'lotes' AND l.medicamento_id = m.id)
        ORDER BY h.data_hora DESC
        LIMIT 500
    ''')
    historico_registros = cursor.fetchall()
    
    return render_template('tabela_historico.html',
                         nome=session['user_nome'],
                         historico=historico_registros)

# API para dados do dashboard
@app.route('/api/dashboard/dados')
def api_dashboard():
    if 'user_id' not in session:
        return jsonify({'erro': 'Não autorizado'}), 401
    
    cursor = db.get_cursor()
    
    cursor.execute('''
        SELECT categoria, COUNT(*) as total 
        FROM medicamentos 
        GROUP BY categoria
    ''')
    categorias = cursor.fetchall()
    
    cursor.execute('''
        SELECT strftime('%Y-%m', data_movimentacao) as mes,
               SUM(CASE WHEN tipo = 'entrada' THEN quantidade ELSE 0 END) as entradas,
               SUM(CASE WHEN tipo = 'saida' THEN quantidade ELSE 0 END) as saidas
        FROM movimentacoes
        GROUP BY mes
        ORDER BY mes DESC
        LIMIT 6
    ''')
    movimentos = cursor.fetchall()
    
    return jsonify({
        'categorias': [{'nome': c[0] or 'Sem categoria', 'total': c[1]} for c in categorias],
        'movimentos': [{'mes': m[0], 'entradas': m[1] or 0, 'saidas': m[2] or 0} for m in movimentos]
    })

# Fechar conexão após cada requisição
@app.teardown_appcontext
def close_database(error):
    db.fechar_conexao()
    ia.fechar_conexao()

if __name__ == '__main__':
    app.run(debug=True)