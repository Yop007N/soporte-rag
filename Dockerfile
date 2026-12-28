FROM python:3.14-slim
RUN useradd --uid 10001 --no-create-home soporte && mkdir /datos && chown soporte /datos
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY web web
COPY documentos /documentos
RUN chown -R soporte /documentos
USER soporte
ENV PYTHONDONTWRITEBYTECODE=1 DATOS=/datos DOCUMENTOS=/documentos ESCUCHA=0.0.0.0
EXPOSE 8100
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD ["python","-c","import urllib.request as u,config;u.urlopen(u.Request('http://127.0.0.1:%d/salud'%config.PUERTO,headers={'Host':sorted(config.HOSTS)[0]}),timeout=4)"]
CMD ["python","app.py"]
