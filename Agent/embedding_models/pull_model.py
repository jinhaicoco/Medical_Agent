from modelscope import snapshot_download
from config.config import _base_dir
# snapshot_download(
#     'BAAI/bge-base-zh-v1.5',
#     cache_dir=str(_base_dir/'Agent'/'embedding_models')
# )

snapshot_download(
    'BAAI/bge-reranker-base',
    cache_dir=str(_base_dir/'Agent'/'embedding_models'/'reranker')
)