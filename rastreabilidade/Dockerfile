FROM python:3.11-slim

WORKDIR /code

# libs nativas exigidas por parsing de documento (docling) e psycopg/asyncpg.
# libgl1/libglib2.0-0/libsm6/libxext6/libxrender1/libxcb1: dependências de
# sistema do opencv-python, puxado transitivamente pelo rapidocr (usado pelo
# Docling na detecção de estrutura de tabela) — sem elas o import de cv2
# falha com "libxcb.so.1: cannot open shared object file".
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    libxcb1 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --no-cache-dir -e .

COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./

EXPOSE 8002

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002", "--reload"]
