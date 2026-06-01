# database_mysql.py
import pymysql
import hashlib
from datetime import datetime
import os
from contextlib import contextmanager

class DatabaseMySQL:
    def __init__(self):
        # Configurações do MySQL
        self.config = {
            'host': 'localhost',
            'user': 'root',
            'password': 'sua_senha_aqui',  # ALTERE PARA SUA SENHA
            'database': 'farmacia_db',
            'charset': 'utf8mb4',
            'autocommit': False
        }
        
        # Criar banco se não existir
        self.criar_banco_se_necessario()
        
        # Criar conexão inicial
        self.conn = None
        self.conectar()
        
        # Criar tabelas
        self.criar_tabelas()
        self.criar_admin_padrao()
    
    def criar_banco_se_necessario(self):
        """Cria o banco de dados se ele não existir"""
        config_sem_db = self.config.copy()
        config_sem_db.pop('database')
        
        conn = pymysql.connect(**config_sem_db)
        cursor = conn.cursor()
        
        try:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {self.config['database']} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            print(f"Banco de dados '{self.config['database']}' verificado/criado")
        except Exception as e:
            print(f"Erro ao criar banco: {e}")
        finally:
            cursor.close()
            conn.close()
    
    def conectar(self):
        """Estabelece conexão com o MySQL"""
        try:
            self.conn = pymysql.connect(**self.config)
            print("Conectado ao MySQL com sucesso!")
        except Exception as e:
            print(f"Erro ao conectar ao MySQL: {e}")
            raise
    
    @contextmanager
    def get_cursor(self):
        """Context manager para obter cursor"""
        cursor = None
        try:
            if not self.conn or not self.conn.open:
                self.conectar()
            cursor = self.conn.cursor(pymysql.cursors.DictCursor)
            yield cursor
            self.conn.commit()
        except Exception as e:
            if self.conn:
                self.conn.rollback()
            print(f"Erro na operação: {e}")
            raise
        finally:
            if cursor:
                cursor.close()
    
    def criar_tabelas(self):
        """Cria todas as tabelas no MySQL"""
        with self.get_cursor() as cursor:
            # Tabela de usuários
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS usuarios (
                    id INT PRIMARY KEY AUTO_INCREMENT,
                    nome VARCHAR(255) NOT NULL,
                    usuario VARCHAR(100) UNIQUE NOT NULL,
                    senha VARCHAR(255) NOT NULL,
                    email VARCHAR(255),
                    nivel_acesso VARCHAR(50) DEFAULT 'usuario',
                    data_criacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            # Tabela de medicamentos
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS medicamentos (
                    id INT PRIMARY KEY AUTO_INCREMENT,
                    codigo_barras VARCHAR(100) UNIQUE,
                    nome VARCHAR(255) NOT NULL,
                    principio_ativo VARCHAR(255),
                    fabricante VARCHAR(255),
                    categoria VARCHAR(100),
                    preco_compra DECIMAL(10,2),
                    preco_venda DECIMAL(10,2),
                    localizacao VARCHAR(100),
                    data_cadastro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            # Tabela de lotes
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS lotes (
                    id INT PRIMARY KEY AUTO_INCREMENT,
                    medicamento_id INT NOT NULL,
                    lote VARCHAR(100) NOT NULL,
                    quantidade INT DEFAULT 0,
                    quantidade_minima INT DEFAULT 10,
                    data_validade DATE NOT NULL,
                    data_entrada DATE DEFAULT CURRENT_DATE,
                    preco_compra DECIMAL(10,2),
                    preco_venda DECIMAL(10,2),
                    FOREIGN KEY (medicamento_id) REFERENCES medicamentos (id) ON DELETE CASCADE,
                    UNIQUE KEY unique_medicamento_lote (medicamento_id, lote)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            # Tabela de movimentações
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS movimentacoes (
                    id INT PRIMARY KEY AUTO_INCREMENT,
                    lote_id INT NOT NULL,
                    medicamento_id INT NOT NULL,
                    tipo ENUM('entrada', 'saida') NOT NULL,
                    quantidade INT NOT NULL,
                    data_movimentacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    usuario_id INT,
                    observacao TEXT,
                    FOREIGN KEY (lote_id) REFERENCES lotes (id),
                    FOREIGN KEY (medicamento_id) REFERENCES medicamentos (id),
                    FOREIGN KEY (usuario_id) REFERENCES usuarios (id),
                    INDEX idx_lote (lote_id),
                    INDEX idx_medicamento (medicamento_id),
                    INDEX idx_data (data_movimentacao)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            # Tabela de histórico
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS historico (
                    id INT PRIMARY KEY AUTO_INCREMENT,
                    tabela VARCHAR(100) NOT NULL,
                    registro_id INT NOT NULL,
                    acao VARCHAR(50) NOT NULL,
                    dados_anteriores TEXT,
                    dados_novos TEXT,
                    usuario_id INT,
                    data_hora TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (usuario_id) REFERENCES usuarios (id),
                    INDEX idx_registro (tabela, registro_id),
                    INDEX idx_data (data_hora)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            print("Tabelas criadas/verificadas com sucesso no MySQL!")
    
    def criar_admin_padrao(self):
        """Cria usuário admin padrão se não existir"""
        with self.get_cursor() as cursor:
            cursor.execute("SELECT * FROM usuarios WHERE usuario = 'admin'")
            if not cursor.fetchone():
                senha_hash = hashlib.sha256('admin123'.encode()).hexdigest()
                cursor.execute('''
                    INSERT INTO usuarios (nome, usuario, senha, nivel_acesso)
                    VALUES (%s, %s, %s, %s)
                ''', ('Administrador', 'admin', senha_hash, 'admin'))
                print("Usuário admin criado com sucesso!")
    
    def verificar_login(self, usuario, senha):
        """Verifica login do usuário"""
        senha_hash = hashlib.sha256(senha.encode()).hexdigest()
        with self.get_cursor() as cursor:
            cursor.execute('''
                SELECT id, nome, usuario, nivel_acesso 
                FROM usuarios 
                WHERE usuario = %s AND senha = %s
            ''', (usuario, senha_hash))
            return cursor.fetchone()
    
    def fechar_conexao(self):
        """Fecha a conexão com o MySQL"""
        if self.conn and self.conn.open:
            self.conn.close()
            print("Conexão MySQL fechada")