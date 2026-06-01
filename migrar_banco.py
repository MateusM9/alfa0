# migrar_dados.py
import sqlite3
from database_mysql import DatabaseMySQL
import hashlib
from datetime import datetime

class MigradorDados:
    def __init__(self):
        self.sqlite_conn = sqlite3.connect('database/farmacia.db')
        self.sqlite_conn.row_factory = sqlite3.Row
        self.mysql_db = DatabaseMySQL()
    
    def migrar_usuarios(self):
        """Migrar usuários do SQLite para MySQL"""
        cursor = self.sqlite_conn.cursor()
        cursor.execute("SELECT * FROM usuarios")
        usuarios = cursor.fetchall()
        
        with self.mysql_db.get_cursor() as mysql_cursor:
            for usuario in usuarios:
                try:
                    mysql_cursor.execute('''
                        INSERT INTO usuarios (id, nome, usuario, senha, email, nivel_acesso, data_criacao)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                        nome = VALUES(nome),
                        senha = VALUES(senha),
                        email = VALUES(email),
                        nivel_acesso = VALUES(nivel_acesso)
                    ''', (
                        usuario['id'],
                        usuario['nome'],
                        usuario['usuario'],
                        usuario['senha'],
                        usuario['email'],
                        usuario['nivel_acesso'],
                        usuario['data_criacao']
                    ))
                except Exception as e:
                    print(f"Erro ao migrar usuário {usuario['usuario']}: {e}")
            
            print(f"✅ Usuários migrados: {len(usuarios)}")
    
    def migrar_medicamentos(self):
        """Migrar medicamentos do SQLite para MySQL"""
        cursor = self.sqlite_conn.cursor()
        cursor.execute("SELECT * FROM medicamentos")
        medicamentos = cursor.fetchall()
        
        with self.mysql_db.get_cursor() as mysql_cursor:
            for med in medicamentos:
                try:
                    mysql_cursor.execute('''
                        INSERT INTO medicamentos (id, codigo_barras, nome, principio_ativo, 
                        fabricante, categoria, preco_compra, preco_venda, localizacao, data_cadastro)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                        nome = VALUES(nome),
                        principio_ativo = VALUES(principio_ativo),
                        preco_venda = VALUES(preco_venda)
                    ''', (
                        med['id'],
                        med['codigo_barras'],
                        med['nome'],
                        med['principio_ativo'],
                        med['fabricante'],
                        med['categoria'],
                        med['preco_compra'],
                        med['preco_venda'],
                        med['localizacao'],
                        med['data_cadastro']
                    ))
                except Exception as e:
                    print(f"Erro ao migrar medicamento {med['nome']}: {e}")
            
            print(f"✅ Medicamentos migrados: {len(medicamentos)}")
    
    def migrar_lotes(self):
        """Migrar lotes do SQLite para MySQL"""
        cursor = self.sqlite_conn.cursor()
        cursor.execute("SELECT * FROM lotes")
        lotes = cursor.fetchall()
        
        with self.mysql_db.get_cursor() as mysql_cursor:
            for lote in lotes:
                try:
                    mysql_cursor.execute('''
                        INSERT INTO lotes (id, medicamento_id, lote, quantidade, 
                        quantidade_minima, data_validade, data_entrada, preco_compra, preco_venda)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                        quantidade = VALUES(quantidade),
                        quantidade_minima = VALUES(quantidade_minima),
                        data_validade = VALUES(data_validade)
                    ''', (
                        lote['id'],
                        lote['medicamento_id'],
                        lote['lote'],
                        lote['quantidade'],
                        lote['quantidade_minima'],
                        lote['data_validade'],
                        lote['data_entrada'],
                        lote['preco_compra'],
                        lote['preco_venda']
                    ))
                except Exception as e:
                    print(f"Erro ao migrar lote {lote['lote']}: {e}")
            
            print(f"✅ Lotes migrados: {len(lotes)}")
    
    def migrar_movimentacoes(self):
        """Migrar movimentações do SQLite para MySQL"""
        cursor = self.sqlite_conn.cursor()
        cursor.execute("SELECT * FROM movimentacoes")
        movimentacoes = cursor.fetchall()
        
        with self.mysql_db.get_cursor() as mysql_cursor:
            for mov in movimentacoes:
                try:
                    mysql_cursor.execute('''
                        INSERT INTO movimentacoes (id, lote_id, medicamento_id, tipo, 
                        quantidade, data_movimentacao, usuario_id, observacao)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ''', (
                        mov['id'],
                        mov['lote_id'],
                        mov['medicamento_id'],
                        mov['tipo'],
                        mov['quantidade'],
                        mov['data_movimentacao'],
                        mov['usuario_id'],
                        mov['observacao']
                    ))
                except Exception as e:
                    print(f"Erro ao migrar movimentação {mov['id']}: {e}")
            
            print(f"✅ Movimentações migradas: {len(movimentacoes)}")
    
    def migrar_historico(self):
        """Migrar histórico do SQLite para MySQL"""
        cursor = self.sqlite_conn.cursor()
        cursor.execute("SELECT * FROM historico")
        historicos = cursor.fetchall()
        
        with self.mysql_db.get_cursor() as mysql_cursor:
            for hist in historicos:
                try:
                    mysql_cursor.execute('''
                        INSERT INTO historico (id, tabela, registro_id, acao, 
                        dados_anteriores, dados_novos, usuario_id, data_hora)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ''', (
                        hist['id'],
                        hist['tabela'],
                        hist['registro_id'],
                        hist['acao'],
                        hist['dados_anteriores'],
                        hist['dados_novos'],
                        hist['usuario_id'],
                        hist['data_hora']
                    ))
                except Exception as e:
                    print(f"Erro ao migrar histórico {hist['id']}: {e}")
            
            print(f"✅ Histórico migrados: {len(historicos)}")
    
    def reset_auto_increment(self):
        """Resetar os auto_increment para o próximo valor"""
        with self.mysql_db.get_cursor() as cursor:
            tabelas = ['usuarios', 'medicamentos', 'lotes', 'movimentacoes', 'historico']
            for tabela in tabelas:
                cursor.execute(f"SELECT MAX(id) as max_id FROM {tabela}")
                result = cursor.fetchone()
                if result and result['max_id']:
                    cursor.execute(f"ALTER TABLE {tabela} AUTO_INCREMENT = {result['max_id'] + 1}")
            print("✅ Auto_increment resetados")
    
    def migrar_tudo(self):
        """Executar todas as migrações"""
        print("🚀 Iniciando migração SQLite → MySQL\n")
        
        print("1. Migrando usuários...")
        self.migrar_usuarios()
        
        print("\n2. Migrando medicamentos...")
        self.migrar_medicamentos()
        
        print("\n3. Migrando lotes...")
        self.migrar_lotes()
        
        print("\n4. Migrando movimentações...")
        self.migrar_movimentacoes()
        
        print("\n5. Migrando histórico...")
        self.migrar_historico()
        
        print("\n6. Resetando auto_increment...")
        self.reset_auto_increment()
        
        print("\n🎉 Migração concluída com sucesso!")
        
        # Fechar conexões
        self.sqlite_conn.close()
        self.mysql_db.fechar_conexao()

if __name__ == "__main__":
    migrador = MigradorDados()
    migrador.migrar_tudo()