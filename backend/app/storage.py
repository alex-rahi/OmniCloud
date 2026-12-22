import os
from pathlib import Path

class Storage:
    def __init__(self, root):
        self.root=Path(root)/"objects"
        self.root.mkdir(parents=True,exist_ok=True)
        self.mode=os.getenv("OBJECT_PROVIDER","local")
        self.bucket=os.getenv("OBJECT_BUCKET","")
        if self.mode == "aws":
            import boto3
            self.client=boto3.client("s3")
        elif self.mode == "azure":
            from azure.identity import DefaultAzureCredential
            from azure.storage.blob import BlobServiceClient
            self.client=BlobServiceClient(os.environ["AZURE_STORAGE_URL"],credential=DefaultAzureCredential()).get_container_client(self.bucket)
        elif self.mode == "gcp":
            from google.cloud import storage
            self.client=storage.Client().bucket(self.bucket)
        elif self.mode != "local":
            raise ValueError("Unknown storage provider")
    def put(self,key,data):
        if self.mode=="local": (self.root/key).write_bytes(data)
        elif self.mode=="aws": self.client.put_object(Bucket=self.bucket,Key=key,Body=data)
        elif self.mode=="azure": self.client.upload_blob(key,data,overwrite=False)
        else: self.client.blob(key).upload_from_string(data,if_generation_match=0)
    def get(self,key):
        if self.mode=="local": return (self.root/key).read_bytes()
        if self.mode=="aws": return self.client.get_object(Bucket=self.bucket,Key=key)["Body"].read()
        if self.mode=="azure": return self.client.download_blob(key).readall()
        return self.client.blob(key).download_as_bytes()
