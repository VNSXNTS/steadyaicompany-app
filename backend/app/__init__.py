from app.core.dotenv import load_env_files as _load_env_files

_load_env_files()  # antes de qualquer módulo ler configuração: o servidor passa a ler o .env sozinho
