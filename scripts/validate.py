"""Offline structure checks, not a replacement for provider or Helm validation."""
import json
from pathlib import Path
import yaml
root=Path(__file__).resolve().parents[1]
n=0
for p in sorted(root.rglob("*.json")):
    if "node_modules" in p.parts or ".next" in p.parts:continue
    obj=json.loads(p.read_text());n+=1
    if p.name=="main.tf.json":
        assert obj["variable"]["enable_billable_resources"]["default"] is False
        for group,resources in obj["resource"].items():
            if group=="terraform_data":continue
            for body in resources.values():assert "terraform_data.approval" in body["depends_on"]
for p in sorted(root.rglob("*.yaml"))+sorted(root.rglob("*.yml")):
    if "templates" in p.parts or "node_modules" in p.parts or ".next" in p.parts:continue
    list(yaml.safe_load_all(p.read_text()));n+=1
print(f"Parsed {n} JSON/YAML files and checked Terraform approval guards.")
