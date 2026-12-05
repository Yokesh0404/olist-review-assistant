"""Step 4: embed every review once and save to data/embeddings.parquet."""
import time
import pandas as pd
from sqlalchemy import create_engine
from sentence_transformers import SentenceTransformer
from src.config import settings

engine = create_engine(settings.DATABASE_URL)
df = pd.read_sql("SELECT review_id, review_text FROM review_docs ORDER BY review_id", engine)
print("Reviews to embed:", len(df))

model = SentenceTransformer(settings.EMBED_MODEL)
start = time.time()
vectors = model.encode(["passage: " + t for t in df["review_text"]],
                       batch_size=64, normalize_embeddings=True, show_progress_bar=True)
print(f"Done in {(time.time() - start) / 60:.1f} minutes, shape {vectors.shape}")

out = pd.DataFrame({"review_id": df["review_id"], "embedding": list(vectors)})
out.to_parquet("data/embeddings.parquet", index=False)
print("Saved data/embeddings.parquet")