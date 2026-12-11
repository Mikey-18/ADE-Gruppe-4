FROM scratch
ADD pakete/ubuntu-root.tar.xz /
ENV LANG=C.UTF-8 TZ=UTC JAVA_HOME=/opt/ade/java SPARK_HOME=/opt/ade/python/pyspark \
    PYTHONPATH=/opt/ade/python PYSPARK_PYTHON=/usr/bin/python3 \
    SPARK_LOCAL_DIRS=/scratch/spark SPARK_WORKER_DIR=/scratch/executors \
    SPARK_DAEMON_MEMORY=256m OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
    PATH=/opt/ade/java/bin:/opt/ade/python/pyspark/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
RUN --mount=type=bind,source=pakete,target=/pakete,ro \
    set -eu; mkdir -p /opt/ade/java /opt/ade/python /opt/ade/cassandra /opt/ade/bin /var/lib/ade/work/kv8-mehrtag; \
    tar -xf /pakete/python-runtime.tar -C /opt/ade/python; \
    tar -xzf /pakete/java.tgz --strip-components=1 -C /opt/ade/java; \
    tar -xzf /pakete/cassandra.tgz --strip-components=1 -C /opt/ade/cassandra; \
    useradd --uid 1699 --create-home --shell /bin/bash ade; \
    ln -s /scratch/native /var/lib/ade/work/datensatzwahl-kv8; \
    ln -s /scratch/duckdb /var/lib/ade/work/kv8-mehrtag/spill; \
    mkdir -p /opt/ade/python/pyspark/conf; \
    printf '%s\n' 'spark.scheduler.minRegisteredResourcesRatio 1.0' 'spark.scheduler.maxRegisteredResourcesWaitingTime 30s' > /opt/ade/python/pyspark/conf/spark-defaults.conf
COPY programme/ /var/lib/ade/work/kv8-mehrtag/
COPY rolle.sh /opt/ade/bin/rolle
COPY cassandra_konfiguration.py /opt/ade/bin/
RUN set -eu; mv /var/lib/ade/work/kv8-mehrtag/kv8-worker /opt/ade/bin/kv8-worker; \
    chmod 0755 /opt/ade/bin/rolle /opt/ade/bin/kv8-worker; chown -R ade:ade /var/lib/ade/work/kv8-mehrtag; \
    python3 -c "import duckdb,pyspark,pyarrow,yaml,psutil; print(duckdb.__version__,pyspark.__version__,pyarrow.__version__)"; \
    java -version; test -x /usr/bin/setpriv
WORKDIR /var/lib/ade/work/kv8-mehrtag
ENTRYPOINT ["/opt/ade/bin/rolle"]
