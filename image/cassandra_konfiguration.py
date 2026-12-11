"""Three Cassandra replicas share a private network. Each node has its own persistent disk."""
from pathlib import Path
import shutil
import sys
import yaml

ip = sys.argv[1]
if ip not in {"192.168.248.3", "192.168.248.4", "192.168.248.5"}:
    raise ValueError(f"Unbekannter Knoten {ip}")
state = Path("/zustand")
for subdir in ["db", "commitlog", "cdc", "hints", "cache", "logs"]:
    (state / subdir).mkdir(exist_ok=True)
conf = state / "conf"
if not conf.exists():
    shutil.copytree("/opt/ade/cassandra/conf", conf)
cfg = conf / "cassandra.yaml"
data = yaml.safe_load(cfg.read_text())
data.pop("allocate_tokens_for_local_replication_factor", None)
data.update(cluster_name="ADE KV8 Docker", num_tokens=16, listen_address=ip, rpc_address=ip,
            endpoint_snitch="GossipingPropertyFileSnitch", data_file_directories=["/zustand/db"],
            commitlog_directory="/zustand/commitlog", cdc_raw_directory="/zustand/cdc",
            hints_directory="/zustand/hints", saved_caches_directory="/zustand/cache",
            commitlog_total_space="128MiB", concurrent_reads=8, concurrent_writes=8, concurrent_compactors=1)
data["seed_provider"][0]["parameters"][0]["seeds"] = "192.168.248.3:7000"
cfg.write_text(yaml.safe_dump(data, sort_keys=False))
(conf / "cassandra-rackdc.properties").write_text("dc=ade_dc\nrack=lokaler_pc\nprefer_local=true\n")
