import json

class HistoricoManager:
    def __init__(self, db):
        self.db = db
    
    def registrar(self, tabela, registro_id, acao, dados_anteriores=None, dados_novos=None, usuario_id=None):
        """Registra uma ação no histórico"""
        cursor = self.db.get_cursor()
        
        dados_anteriores_json = json.dumps(dados_anteriores, default=str, ensure_ascii=False) if dados_anteriores else None
        dados_novos_json = json.dumps(dados_novos, default=str, ensure_ascii=False) if dados_novos else None
        
        cursor.execute('''
            INSERT INTO historico (tabela, registro_id, acao, dados_anteriores, dados_novos, usuario_id)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (tabela, registro_id, acao, dados_anteriores_json, dados_novos_json, usuario_id))
        
        self.db.get_connection().commit()
    
    def buscar_historico(self, tabela=None, registro_id=None, acao=None, data_inicio=None, data_fim=None, limite=100):
        """Busca histórico com filtros"""
        cursor = self.db.get_cursor()
        query = "SELECT * FROM historico WHERE 1=1"
        params = []
        
        if tabela:
            query += " AND tabela = ?"
            params.append(tabela)
        
        if registro_id:
            query += " AND registro_id = ?"
            params.append(registro_id)
        
        if acao:
            query += " AND acao = ?"
            params.append(acao)
        
        if data_inicio:
            query += " AND data_hora >= ?"
            params.append(data_inicio)
        
        if data_fim:
            query += " AND data_hora <= ?"
            params.append(data_fim)
        
        query += " ORDER BY data_hora DESC LIMIT ?"
        params.append(limite)
        
        cursor.execute(query, params)
        return cursor.fetchall()
    
    def buscar_por_medicamento(self, medicamento_id, limite=50):
        """Busca histórico de um medicamento específico (inclui seus lotes)"""
        cursor = self.db.get_cursor()
        cursor.execute('''
            SELECT h.*, u.nome as usuario_nome
            FROM historico h
            LEFT JOIN usuarios u ON h.usuario_id = u.id
            WHERE (h.tabela = 'medicamentos' AND h.registro_id = ?)
               OR (h.tabela = 'lotes' AND h.registro_id IN (
                   SELECT id FROM lotes WHERE medicamento_id = ?
               ))
               OR (h.tabela = 'movimentacoes' AND h.registro_id IN (
                   SELECT id FROM movimentacoes WHERE medicamento_id = ?
               ))
            ORDER BY h.data_hora DESC
            LIMIT ?
        ''', (medicamento_id, medicamento_id, medicamento_id, limite))
        
        return cursor.fetchall()