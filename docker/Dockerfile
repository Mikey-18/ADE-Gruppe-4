# Lokale, bereits auf SHA-256 geprüfte Pakete. Kein apt, pip oder Docker Hub.
FROM scratch
ADD ubuntu-root.tar.xz /
ARG ADE_UID=1699
ENV LANG=C.UTF-8 TZ=Europe/Amsterdam JAVA_HOME=/opt/ade/java \
    SPARK_HOME=/opt/ade/python/pyspark PYTHONPATH=/opt/ade/python \
    PYSPARK_PYTHON=/usr/bin/python3 SPARK_LOCAL_DIRS=/scratch/spark \
    SPARK_WORKER_DIR=/scratch/executors SPARK_DAEMON_MEMORY=256m \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 \
    PATH=/opt/ade/java/bin:/opt/ade/python/pyspark/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
RUN --mount=type=bind,target=/pakete,ro \
    set -eu; mkdir -p /opt/ade/java /opt/ade/python; \
    tar -xf /pakete/python-runtime.tar -C /opt/ade/python; \
    tar -xzf /pakete/java.tgz --strip-components=1 -C /opt/ade/java; \
    useradd --non-unique --uid "$ADE_UID" --no-create-home --shell /bin/bash ade; \
    mkdir -p /opt/ade/python/pyspark/conf; \
    printf '%s\n' 'spark.scheduler.minRegisteredResourcesRatio 1.0' 'spark.scheduler.maxRegisteredResourcesWaitingTime 30s' > /opt/ade/python/pyspark/conf/spark-defaults.conf; \
    command -v xz; test -f /usr/share/zoneinfo/Europe/Amsterdam; \
    python3 -c "import duckdb,pyspark,pyarrow; assert (duckdb.__version__,pyspark.__version__,pyarrow.__version__)==('2.0.1','4.0.1','20.0.0')"; \
    java -XX:ActiveProcessorCount=1 -version
WORKDIR /tmp
USER ade
CMD ["python3", "--version"]
