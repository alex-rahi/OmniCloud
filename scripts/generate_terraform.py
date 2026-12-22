"""Regenerate review-only Terraform blueprints. Never invokes Terraform."""
from pathlib import Path
import json
root=Path(__file__).resolve().parents[1]/"infrastructure/terraform"
def write(cloud,providers,variables,resources,provider=None,outputs=None):
    variables={"enable_billable_resources":{"type":"bool","default":False},**variables}
    config={"terraform":{"required_version":">= 1.5.0","required_providers":providers},
            "variable":variables,"resource":{"terraform_data":{"approval":{"lifecycle":{"precondition":[{"condition":"${var.enable_billable_resources}","error_message":"Review-only blueprint. Billable provisioning is disabled by default."}]}}},**resources}}
    if provider: config["provider"]=provider
    if outputs: config["output"]=outputs
    (root/cloud/"main.tf.json").write_text(json.dumps(config,indent=2)+"\n")
def v(t="string",default=None,sensitive=False):
    d={"type":t}
    if default is not None:d["default"]=default
    if sensitive:d["sensitive"]=True
    return d
def r(**kw): return {"depends_on":["terraform_data.approval"],**kw}
def ref(s):return "${"+s+"}"
trust=lambda service:json.dumps({"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":service},"Action":"sts:AssumeRole"}]})
aws={
"aws_vpc":{"main":r(cidr_block="10.10.0.0/16",enable_dns_hostnames=True,enable_dns_support=True)},
"aws_internet_gateway":{"main":r(vpc_id=ref("aws_vpc.main.id"))},
"aws_subnet":{"public":r(count=2,vpc_id=ref("aws_vpc.main.id"),cidr_block=ref("cidrsubnet(aws_vpc.main.cidr_block, 8, count.index)"),availability_zone=ref("var.zones[count.index]"),map_public_ip_on_launch=True,tags={"kubernetes.io/role/elb":"1"}),"private":r(count=2,vpc_id=ref("aws_vpc.main.id"),cidr_block=ref("cidrsubnet(aws_vpc.main.cidr_block, 8, count.index + 10)"),availability_zone=ref("var.zones[count.index]"),tags={"kubernetes.io/role/internal-elb":"1"})},
"aws_eip":{"nat":r(count=2,domain="vpc")},
"aws_nat_gateway":{"main":r(count=2,allocation_id=ref("aws_eip.nat[count.index].id"),subnet_id=ref("aws_subnet.public[count.index].id"),depends_on=["terraform_data.approval","aws_internet_gateway.main"])},
"aws_route_table":{"public":r(vpc_id=ref("aws_vpc.main.id"),route=[{"cidr_block":"0.0.0.0/0","gateway_id":ref("aws_internet_gateway.main.id")}]),"private":r(count=2,vpc_id=ref("aws_vpc.main.id"),route=[{"cidr_block":"0.0.0.0/0","nat_gateway_id":ref("aws_nat_gateway.main[count.index].id")}])},
"aws_route_table_association":{"public":r(count=2,subnet_id=ref("aws_subnet.public[count.index].id"),route_table_id=ref("aws_route_table.public.id")),"private":r(count=2,subnet_id=ref("aws_subnet.private[count.index].id"),route_table_id=ref("aws_route_table.private[count.index].id"))},
"aws_iam_role":{"cluster":r(name="omnicloud-eks-cluster",assume_role_policy=trust("eks.amazonaws.com")),"nodes":r(name="omnicloud-eks-nodes",assume_role_policy=trust("ec2.amazonaws.com"))},
"aws_iam_role_policy_attachment":{"cluster":r(role=ref("aws_iam_role.cluster.name"),policy_arn="arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"),"nodes":r(for_each=ref('toset(["AmazonEKSWorkerNodePolicy","AmazonEKS_CNI_Policy","AmazonEC2ContainerRegistryReadOnly"])'),role=ref("aws_iam_role.nodes.name"),policy_arn="arn:aws:iam::aws:policy/${each.value}")},
"aws_eks_cluster":{"main":r(name="omnicloud",role_arn=ref("aws_iam_role.cluster.arn"),vpc_config={"subnet_ids":ref("aws_subnet.private[*].id"),"endpoint_private_access":True,"endpoint_public_access":False},depends_on=["terraform_data.approval","aws_iam_role_policy_attachment.cluster"])},
"aws_eks_node_group":{"main":r(cluster_name=ref("aws_eks_cluster.main.name"),node_group_name="workspace",node_role_arn=ref("aws_iam_role.nodes.arn"),subnet_ids=ref("aws_subnet.private[*].id"),scaling_config={"desired_size":2,"min_size":2,"max_size":5},depends_on=["terraform_data.approval","aws_iam_role_policy_attachment.nodes","aws_route_table_association.private"])},
"aws_ecr_repository":{"images":r(name="omniworkspace",image_tag_mutability="IMMUTABLE",image_scanning_configuration={"scan_on_push":True})},
"aws_db_subnet_group":{"main":r(name="omnicloud",subnet_ids=ref("aws_subnet.private[*].id"))},
"aws_security_group":{"db":r(name="omnicloud-data",vpc_id=ref("aws_vpc.main.id"),ingress=[{"from_port":5432,"to_port":5432,"protocol":"tcp","security_groups":[ref("aws_eks_cluster.main.vpc_config[0].cluster_security_group_id")]}])},
"aws_db_instance":{"main":r(identifier="omnicloud",engine="postgres",instance_class="db.t4g.micro",allocated_storage=20,db_name="workspace",username="workspace",manage_master_user_password=True,db_subnet_group_name=ref("aws_db_subnet_group.main.name"),vpc_security_group_ids=[ref("aws_security_group.db.id")],multi_az=True,storage_encrypted=True,publicly_accessible=False,backup_retention_period=7,skip_final_snapshot=False,final_snapshot_identifier="omnicloud-final",deletion_protection=True)},
"aws_s3_bucket":{"main":r(bucket=ref("var.bucket_name"))},
"aws_s3_bucket_public_access_block":{"main":r(bucket=ref("aws_s3_bucket.main.id"),block_public_acls=True,block_public_policy=True,ignore_public_acls=True,restrict_public_buckets=True)}
}
write("aws",{"aws":{"source":"hashicorp/aws","version":"~> 5.0"}},{"region":v(default="us-east-1"),"zones":v("list(string)",["us-east-1a","us-east-1b"]),"bucket_name":v()},aws,{"aws":{"region":ref("var.region")}})
az={
"azurerm_resource_group":{"main":r(name=ref("var.name"),location=ref("var.region"))},
"azurerm_virtual_network":{"main":r(name="workspace",location=ref("azurerm_resource_group.main.location"),resource_group_name=ref("azurerm_resource_group.main.name"),address_space=["10.20.0.0/16"])},
"azurerm_subnet":{"nodes":r(name="nodes",resource_group_name=ref("azurerm_resource_group.main.name"),virtual_network_name=ref("azurerm_virtual_network.main.name"),address_prefixes=["10.20.1.0/24"]),"db":r(name="database",resource_group_name=ref("azurerm_resource_group.main.name"),virtual_network_name=ref("azurerm_virtual_network.main.name"),address_prefixes=["10.20.2.0/24"],delegation={"name":"postgres","service_delegation":{"name":"Microsoft.DBforPostgreSQL/flexibleServers","actions":["Microsoft.Network/virtualNetworks/subnets/join/action"]}})},
"azurerm_kubernetes_cluster":{"main":r(name=ref("var.name"),location=ref("azurerm_resource_group.main.location"),resource_group_name=ref("azurerm_resource_group.main.name"),dns_prefix=ref("var.name"),private_cluster_enabled=True,default_node_pool={"name":"default","node_count":2,"vm_size":"Standard_D2s_v5","vnet_subnet_id":ref("azurerm_subnet.nodes.id")},identity={"type":"SystemAssigned"},oidc_issuer_enabled=True,workload_identity_enabled=True)},
"azurerm_container_registry":{"main":r(name=ref("var.storage_name"),resource_group_name=ref("azurerm_resource_group.main.name"),location=ref("azurerm_resource_group.main.location"),sku="Basic",admin_enabled=False)},
"azurerm_role_assignment":{"pull":r(scope=ref("azurerm_container_registry.main.id"),role_definition_name="AcrPull",principal_id=ref("azurerm_kubernetes_cluster.main.kubelet_identity[0].object_id"))},
"azurerm_private_dns_zone":{"db":r(name="omnicloud.postgres.database.azure.com",resource_group_name=ref("azurerm_resource_group.main.name"))},
"azurerm_private_dns_zone_virtual_network_link":{"db":r(name="workspace",resource_group_name=ref("azurerm_resource_group.main.name"),private_dns_zone_name=ref("azurerm_private_dns_zone.db.name"),virtual_network_id=ref("azurerm_virtual_network.main.id"))},
"azurerm_postgresql_flexible_server":{"main":r(name=ref("var.name"),resource_group_name=ref("azurerm_resource_group.main.name"),location=ref("azurerm_resource_group.main.location"),version="16",delegated_subnet_id=ref("azurerm_subnet.db.id"),private_dns_zone_id=ref("azurerm_private_dns_zone.db.id"),public_network_access_enabled=False,administrator_login="workspaceadmin",administrator_password=ref("var.db_password"),storage_mb=32768,sku_name="GP_Standard_D2s_v3",backup_retention_days=7,depends_on=["terraform_data.approval","azurerm_private_dns_zone_virtual_network_link.db"])},
"azurerm_postgresql_flexible_server_database":{"main":r(name="workspace",server_id=ref("azurerm_postgresql_flexible_server.main.id"),charset="UTF8",collation="en_US.utf8")},
"azurerm_storage_account":{"main":r(name=ref("var.storage_name"),resource_group_name=ref("azurerm_resource_group.main.name"),location=ref("azurerm_resource_group.main.location"),account_tier="Standard",account_replication_type="ZRS",allow_nested_items_to_be_public=False)},
"azurerm_storage_container":{"main":r(name="workspace",storage_account_id=ref("azurerm_storage_account.main.id"),container_access_type="private")}
}
write("azure",{"azurerm":{"source":"hashicorp/azurerm","version":"~> 4.0"}},{"name":v(),"region":v(default="eastus"),"storage_name":v(),"subscription_id":v(),"db_password":v(sensitive=True)},az,{"azurerm":{"features":{},"subscription_id":ref("var.subscription_id")}})
gcp={
"google_compute_network":{"main":r(name="omnicloud",auto_create_subnetworks=False)},
"google_compute_subnetwork":{"main":r(name="workspace",region=ref("var.region"),network=ref("google_compute_network.main.id"),ip_cidr_range="10.30.0.0/20",private_ip_google_access=True,secondary_ip_range=[{"range_name":"pods","ip_cidr_range":"10.31.0.0/16"},{"range_name":"services","ip_cidr_range":"10.32.0.0/20"}])},
"google_compute_router":{"main":r(name="workspace",region=ref("var.region"),network=ref("google_compute_network.main.id"))},
"google_compute_router_nat":{"main":r(name="workspace",router=ref("google_compute_router.main.name"),region=ref("var.region"),nat_ip_allocate_option="AUTO_ONLY",source_subnetwork_ip_ranges_to_nat="ALL_SUBNETWORKS_ALL_IP_RANGES")},
"google_container_cluster":{"main":r(name="omnicloud",location=ref("var.region"),network=ref("google_compute_network.main.id"),subnetwork=ref("google_compute_subnetwork.main.id"),remove_default_node_pool=True,initial_node_count=1,deletion_protection=True,private_cluster_config={"enable_private_nodes":True,"enable_private_endpoint":True,"master_ipv4_cidr_block":"172.16.0.0/28"},ip_allocation_policy={"cluster_secondary_range_name":"pods","services_secondary_range_name":"services"},workload_identity_config={"workload_pool":"${var.project}.svc.id.goog"})},
"google_service_account":{"nodes":r(account_id="omnicloud-nodes")},
"google_project_iam_member":{"pull":r(project=ref("var.project"),role="roles/artifactregistry.reader",member="serviceAccount:${google_service_account.nodes.email}"),"logs":r(project=ref("var.project"),role="roles/logging.logWriter",member="serviceAccount:${google_service_account.nodes.email}"),"metrics":r(project=ref("var.project"),role="roles/monitoring.metricWriter",member="serviceAccount:${google_service_account.nodes.email}")},
"google_container_node_pool":{"main":r(name="workspace",location=ref("var.region"),cluster=ref("google_container_cluster.main.name"),node_count=1,node_config={"machine_type":"e2-standard-2","service_account":ref("google_service_account.nodes.email"),"oauth_scopes":["https://www.googleapis.com/auth/cloud-platform"]},autoscaling={"min_node_count":1,"max_node_count":3})},
"google_artifact_registry_repository":{"main":r(location=ref("var.region"),repository_id="workspace",format="DOCKER")},
"google_compute_global_address":{"db":r(name="workspace-db",purpose="VPC_PEERING",address_type="INTERNAL",prefix_length=16,network=ref("google_compute_network.main.id"))},
"google_service_networking_connection":{"db":r(network=ref("google_compute_network.main.id"),service="servicenetworking.googleapis.com",reserved_peering_ranges=[ref("google_compute_global_address.db.name")])},
"google_sql_database_instance":{"main":r(name=ref("var.name"),region=ref("var.region"),database_version="POSTGRES_16",deletion_protection=True,settings={"tier":"db-custom-2-7680","availability_type":"REGIONAL","ip_configuration":{"ipv4_enabled":False,"private_network":ref("google_compute_network.main.id")},"backup_configuration":{"enabled":True,"point_in_time_recovery_enabled":True}},depends_on=["terraform_data.approval","google_service_networking_connection.db"])},
"google_sql_database":{"main":r(name="workspace",instance=ref("google_sql_database_instance.main.name"))},
"google_storage_bucket":{"main":r(name=ref("var.bucket_name"),location=ref("var.region"),uniform_bucket_level_access=True,public_access_prevention="enforced",versioning={"enabled":True})}
}
write("gcp",{"google":{"source":"hashicorp/google","version":"~> 6.0"}},{"project":v(),"region":v(default="us-central1"),"name":v(),"bucket_name":v()},gcp,{"google":{"project":ref("var.project"),"region":ref("var.region")}})
cf={"cloudflare_load_balancer_monitor":{"ready":r(account_id=ref("var.account_id"),type="https",method="GET",path="/health/ready",expected_codes="200",interval=60,timeout=5,retries=2)},
"cloudflare_load_balancer_pool":{"clouds":r(for_each=ref("var.origins"),account_id=ref("var.account_id"),name=ref("each.key"),monitor=ref("cloudflare_load_balancer_monitor.ready.id"),minimum_origins=1,origins=[{"name":ref("each.key"),"address":ref("each.value")}])},
"cloudflare_load_balancer":{"main":r(zone_id=ref("var.zone_id"),name=ref("var.hostname"),default_pool_ids=[ref('cloudflare_load_balancer_pool.clouds["aws"].id'),ref('cloudflare_load_balancer_pool.clouds["azure"].id'),ref('cloudflare_load_balancer_pool.clouds["gcp"].id')],fallback_pool_id=ref('cloudflare_load_balancer_pool.clouds["gcp"].id'),proxied=True,steering_policy="off")}}
write("cloudflare",{"cloudflare":{"source":"cloudflare/cloudflare","version":"~> 4.0"}},{"account_id":v(),"zone_id":v(),"hostname":v(),"origins":v("map(string)")},cf)
