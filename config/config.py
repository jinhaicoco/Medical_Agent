from pathlib import Path
from pydantic_settings import BaseSettings,SettingsConfigDict

_base_dir=Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_base_dir/'.env'),env_file_encoding='utf-8')
    MIMO_API_KEY:str
    MIMO_BASE_URL:str
    MIMO_MODEL:str='mimo-v2.5-pro'
    vector_dir:str=str(_base_dir/'Agent'/'vector_db')
    rerank_path :str= str(_base_dir / "Agent/embedding_models/reranker/models/BAAI--bge-reranker-base/snapshots/master")

    DEEPSEEK_API_KEY:str
    DEEPSEEK_BASE_URL:str
    DEEPSEEK_MODEL:str

    DATABASE_URL:str




settings = Settings()