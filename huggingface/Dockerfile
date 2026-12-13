# NEXUS_TRADE على Hugging Face Spaces (مجاني ومن غير فيزا).
# الـ Space فيه الملف ده بس: بيسحب آخر نسخة من GitLab عند كل تشغيل ويشغّل المنصة.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH NEXUS_CLOUD=1 PYTHONUNBUFFERED=1
WORKDIR /home/user
RUN git clone --depth 1 https://gitlab.com/hossammoelsherif-916/trade-agent.git app \
 && pip install --no-cache-dir --user -r app/requirements.txt
WORKDIR /home/user/app
EXPOSE 7860
# كل ما الـ Space يصحى بيجيب آخر تحديث من GitLab
CMD sh -c "git pull --ff-only -q || true; pip install -q --user -r requirements.txt || true; \
  exec streamlit run app.py --server.port 7860 --server.address 0.0.0.0 --server.headless true \
  --server.enableXsrfProtection false --server.enableCORS false"
