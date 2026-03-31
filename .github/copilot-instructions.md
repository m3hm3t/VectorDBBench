# Copilot Instructions

## SSH / SCP to VMs
- Always use: `ssh -i ~/.ssh/id_rsa_nopass azureuser@<host>`
- Always use: `scp -i ~/.ssh/id_rsa_nopass <src> azureuser@<host>:<dst>`
- Add `-o StrictHostKeyChecking=no` when connecting to a new/recreated VM

## Azure VM details
- Resource group (eastus): `pg-diskann-rg`
- Resource group (australia east): `pg-diskann-rg-auseast`
- VM names follow pattern: `pg-diskann-vm-d32v6`, `pg-diskann-vm-d32v6-2`, `pg-diskann-vm-d32v6-3`, `pg-diskann-vm-d32v6-auseast`

## Running commands remotely via Azure CLI
```bash
az vm run-command invoke \
  --resource-group pg-diskann-rg \
  --name <vm-name> \
  --command-id RunShellScript \
  --scripts @/tmp/<script>.sh \
  --query "value[0].message" -o tsv
```

## PostgreSQL on VMs
- pgenv install path: `~/.pgenv/pgsql/bin` (symlink) or `~/.pgenv/pgsql-17.7/bin`
- Always set PATH on VM: `export PATH=~/.pgenv/pgsql/bin:$PATH`
- Default DB user: `postgres`, password: `bench123`, dbname: `vectordb`

## VectorDBBench on VMs
- Repo location: `~/VectorDBBench`
- Activate venv: `source ~/VectorDBBench/.venv/bin/activate`
- Results location on VM: `~/VectorDBBench/vectordb_bench/results/`
- Results location locally: `/root/VectorDBBench/vectordb_bench/results/`

## Copying results back locally
```bash
scp -i ~/.ssh/id_rsa_nopass azureuser@<host>:~/VectorDBBench/vectordb_bench/results/<type>/<file>.json \
    /root/VectorDBBench/vectordb_bench/results/<type>/
```
