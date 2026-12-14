FROM python:3.12-slim-bookworm
WORKDIR /app
RUN useradd --create-home --uid 10001 knowledge && mkdir /store && chown knowledge:knowledge /store
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ko ko
COPY web web
USER knowledge
ENV KNOWLEDGE_DB=/store/knowledgeops.sqlite
EXPOSE 8000
CMD ["uvicorn","ko.api:app","--host","0.0.0.0","--port","8000"]
