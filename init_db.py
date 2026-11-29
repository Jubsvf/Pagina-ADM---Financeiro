import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv(override=True)

# Criar todas as tabelas
from database import engine, Base
import models  # noqa: registra todos os modelos

print("Criando tabelas no Neon...")
Base.metadata.create_all(bind=engine)
print("Tabelas criadas com sucesso!")

# Rodar migrations
from migrations import run_migrations
run_migrations()
print("Migrations aplicadas!")
