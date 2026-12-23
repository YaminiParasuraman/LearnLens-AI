"""Small int8 build of all-MiniLM-L6-v2. Also run at Docker build time to download it."""
from fastembed import TextEmbedding
from fastembed.common.model_description import ModelSource, PoolingType

NAME = "all-MiniLM-L6-v2-int8"


def load_model() -> TextEmbedding:
    if not any(m["model"] == NAME for m in TextEmbedding.list_supported_models()):
        TextEmbedding.add_custom_model(
            model=NAME,
            pooling=PoolingType.MEAN,
            normalization=True,
            sources=ModelSource(hf="Xenova/all-MiniLM-L6-v2"),
            dim=384,
            model_file="onnx/model_quantized.onnx",
        )
    # No memory arena: ONNX Runtime releases working memory instead of holding it.
    return TextEmbedding(model_name=NAME, threads=1, enable_cpu_mem_arena=False)


if __name__ == "__main__":
    load_model()
