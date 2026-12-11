#!/bin/bash
set -euo pipefail
export HOME=/home/ade
if [[ "$1" == cassandra ]]; then
    install -d -o ade -g ade /zustand
    export CASSANDRA_HOME=/opt/ade/cassandra CASSANDRA_CONF=/zustand/conf CASSANDRA_LOG_DIR=/zustand/logs
    export MAX_HEAP_SIZE=768M HEAP_NEWSIZE=160M
    setpriv --reuid=ade --regid=ade --init-groups python3 /opt/ade/bin/cassandra_konfiguration.py "$2"
    exec setpriv --reuid=ade --regid=ade --init-groups "$CASSANDRA_HOME/bin/cassandra" -f
fi
install -d -o ade -g ade /versuch /scratch/native /scratch/spark /scratch/duckdb /scratch/executors
ln -sfn /opt/ade/bin/kv8-worker /scratch/native/kv8-worker
export SPARK_LOCAL_IP="$2"
case "$1" in
    steuerung|duckdb) exec setpriv --reuid=ade --regid=ade --init-groups sleep infinity ;;
    gateway) args=(org.apache.spark.deploy.master.Master --host "$2" --port 7077 --webui-port 8080) ;;
    worker) args=(org.apache.spark.deploy.worker.Worker --host "$2" --cores 2 --memory 1536m --webui-port 8081 spark://192.168.248.2:7077) ;;
    *) exit 2 ;;
esac
exec setpriv --reuid=ade --regid=ade --init-groups "$SPARK_HOME/bin/spark-class" "${args[@]}"
