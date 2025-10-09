locals {
    security_groups_vpc_id = "vpc-49ce722e"
    rds_security_group = "sg-35bd664d"
    psiq_ip_addresses = "0.0.0.0/0"
}

data aws_security_group prometheus_security_group {
  tags = {
    Name="psi-eks-node"
  }
}

# Lambdas
resource aws_security_group maskhub_lambdas_sg {
  name = "maskhub-lambdas-sg-${var.environment}"
  description = "Security group for Lambdas for MaskHub ${var.environment}"
  vpc_id = local.security_groups_vpc_id
  lifecycle {
    prevent_destroy = true
  }
}

resource aws_security_group_rule maskhub_lambdas_egress_rds {
  type = "egress"
  from_port = 5432
  to_port = 5432
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_lambdas_sg.id
  source_security_group_id = local.rds_security_group
  description = "Allows Lambda access to RDS databases in staging and prod"
}

resource aws_security_group_rule maskhub_lambdas_egress_mssql {
  type = "egress"
  from_port = 1433
  to_port = 1433
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_lambdas_sg.id
  cidr_blocks = ["0.0.0.0/0"]
  description = "Allows Lambda access to MSSQL databases in staging and prod"
}

resource aws_security_group_rule maskhub_lambdas_egress_https {
  type = "egress"
  from_port = 443
  to_port = 443
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_lambdas_sg.id
  cidr_blocks = ["0.0.0.0/0"]
  description = "Allows Lambda HTTPS access to all IPs. Known destinations: MaskHub server, AWS Secrets Manager"
}

resource aws_security_group_rule maskhub_lambdas_egress_mes_old_server {
  type = "egress"
  from_port = 8081
  to_port = 8081
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_lambdas_sg.id
  cidr_blocks = ["10.10.100.150/32"]
  description = "Allows Lambda access to MES container server"
}

resource aws_security_group_rule maskhub_lambdas_egress_mes_new_server {
  type = "egress"
  from_port = 9095
  to_port = 9095
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_lambdas_sg.id
  cidr_blocks = ["10.10.100.150/32"]
  description = "Allows Lambda access to MES container server"
}

resource aws_security_group_rule maskhub_lambdas_egress_mes_other_server {
  type = "egress"
  from_port = 8085
  to_port = 8085
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_lambdas_sg.id
  cidr_blocks = ["10.10.100.150/32"]
  description = "Allows Lambda access to MES container server"
}

resource aws_security_group_rule maskhub_lambdas_egress_smtp_587 {
  type = "egress"
  from_port = 587
  to_port = 587
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_lambdas_sg.id
  cidr_blocks = ["0.0.0.0/0"]
  description = "Allows Lambda to outbound traffic to SMTP server on port 587"
}

resource aws_security_group_rule maskhub_lambdas_egress_smtp_25 {
  type = "egress"
  from_port = 25
  to_port = 25
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_lambdas_sg.id
  cidr_blocks = ["0.0.0.0/0"]
  description = "Allows Lambda to outbound traffic to SMTP server on port 587"
}

resource aws_security_group_rule maskhub_lambdas_egress_redis {
  type = "egress"
  from_port = 6379
  to_port = 6379
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_lambdas_sg.id
  source_security_group_id = aws_security_group.maskhub_elasticache_sg.id
  description = "Allows outbound Redis traffic from Lambda functions to ElastiCache security group."
}

resource aws_security_group_rule maskhub_lambdas_egress_sftp {
  type = "egress"
  from_port = 22
  to_port = 22
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_lambdas_sg.id
  cidr_blocks = ["204.174.0.0/16"]
  description = "Allows SFTP traffic to GlobalFoundries data sharing server"
}

# ElastiCache
resource aws_security_group maskhub_elasticache_sg {
  name = "maskhub-elasticache-sg-${var.environment}"
  description = "Security group for ElastiCache for MaskHub ${var.environment}"

  lifecycle {
    prevent_destroy = true
  }
}

resource aws_security_group_rule maskhub_elasticache_ingress_lambdas {
  type = "ingress"
  from_port = 6379
  to_port = 6379
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_elasticache_sg.id
  source_security_group_id = aws_security_group.maskhub_lambdas_sg.id
  description = "Allows inbound traffic from lambdas security group"
}

resource aws_security_group_rule maskhub_elasticache_ingress_ecs_tasks {
  type = "ingress"
  from_port = 6379
  to_port = 6379
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_elasticache_sg.id
  source_security_group_id = aws_security_group.maskhub_ecs_sg.id
  description = "Allows inbound traffic from ecs tasks security group"
}

resource aws_security_group_rule maskhub_elasticache_ingress_prod_ec2 {
  type = "ingress"
  from_port = 6379
  to_port = 6379
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_elasticache_sg.id
  source_security_group_id = "sg-0ed23a0467e5cf34f"
  description = "Allows inbound traffic from production EC2 server security group"
}

resource aws_security_group_rule maskhub_elasticache_ingress_staging_ec2 {
  type = "ingress"
  from_port = 6379
  to_port = 6379
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_elasticache_sg.id
  source_security_group_id = "sg-ba243ec1"
  description = "Allows inbound traffic from staging EC2 server security group"
}

# Load Balancer
resource aws_security_group maskhub_load_balancer_sg {
  name = "maskhub-load-balancer-sg-${var.environment}"
  description = "Security group for the Load Balancer in ${var.environment}"
  vpc_id = local.security_groups_vpc_id

  lifecycle {
    prevent_destroy = true
  }
}

resource aws_security_group_rule maskhub_load_balancer_ingress_https {
  type = "ingress"
  from_port = 443
  to_port = 443
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_load_balancer_sg.id
  cidr_blocks = [local.psiq_ip_addresses]
  description = "Allows HTTPS inbound traffic to load balancer"
}

resource aws_security_group_rule maskhub_load_balancer_ingress_http {
  type = "ingress"
  from_port = 80
  to_port = 80
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_load_balancer_sg.id
  cidr_blocks = [local.psiq_ip_addresses]
  description = "Allows HTTP inbound traffic to load balancer"
}

resource aws_security_group_rule maskhub_load_balancer_egress_https {
  type = "egress"
  from_port = 443
  to_port = 443
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_load_balancer_sg.id
  cidr_blocks = ["0.0.0.0/0"]
  description = "Allow egress HTTPS traffic to all ips in the VPC"
}

resource aws_security_group_rule maskhub_load_balancer_egress_container {
  type = "egress"
  from_port = 5000
  to_port = 5000
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_load_balancer_sg.id
  source_security_group_id = aws_security_group.maskhub_ecs_sg.id
  description = "Allows outbound container traffic from load balancer to ECS security group."
}

# ECS Cluster Tasks
resource aws_security_group maskhub_ecs_sg {
  name = "maskhub-ecs-sg-${var.environment}"
  description = "Security group for the Maskhub ${var.environment} ECS task"
  vpc_id = local.security_groups_vpc_id

  lifecycle {
    prevent_destroy = true
  }
}

resource aws_security_group_rule maskhub_ecs_ingress_load_balancer {
  type = "ingress"
  from_port = 5000
  to_port = 5000
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  source_security_group_id = aws_security_group.maskhub_load_balancer_sg.id
  description = "Allows inbound traffic on container from load balancer security group."
}

resource aws_security_group_rule maskhub_ecs_ingress_psiq_internal_vpc {
  type = "ingress"
  from_port = 5000
  to_port = 5000
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  cidr_blocks = [local.psiq_ip_addresses]
  description = "Allows VPC traffic to ECS tasks"
}

resource aws_security_group_rule maskhub_ecs_ingress_prometheus {
  type = "ingress"
  from_port = 5000
  to_port = 5000
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  source_security_group_id = data.aws_security_group.prometheus_security_group.id
  description = "Allows inbound traffic on container from Prometheus monitoring."
}

resource aws_security_group_rule maskhub_ecs_egress_rds {
  type = "egress"
  from_port = 5432
  to_port = 5432
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  source_security_group_id = local.rds_security_group
  description = "Allows ECS tasks access to RDS databases in staging and prod"
}

resource aws_security_group_rule maskhub_ecs_egress_mssql {
  type = "egress"
  from_port = 1433
  to_port = 1433
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  cidr_blocks = ["0.0.0.0/0"]
  description = "Allows ECS tasks access to MSSQL databases in staging and prod"
}

resource aws_security_group_rule maskhub_ecs_egress_https {
  type = "egress"
  from_port = 443
  to_port = 443
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  cidr_blocks = ["0.0.0.0/0"]
  description = "Allows ECS tasks HTTPS access to all IPs. Known destinations: MaskHub server, AWS Secrets Manager, AWS CloudWatch"
}

resource aws_security_group_rule maskhub_ecs_egress_smtp_587 {
  type = "egress"
  from_port = 587
  to_port = 587
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  cidr_blocks = ["0.0.0.0/0"]
  description = "Allows ECS tasks to outbound traffic to SMTP server on port 587"
}

resource aws_security_group_rule maskhub_ecs_egress_smtp_25 {
  type = "egress"
  from_port = 25
  to_port = 25
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  cidr_blocks = ["0.0.0.0/0"]
  description = "Allows ECS tasks to outbound traffic to SMTP server on port 587"
}

resource aws_security_group_rule maskhub_ecs_egress_redis {
  type = "egress"
  from_port = 6379
  to_port = 6379
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  source_security_group_id = aws_security_group.maskhub_elasticache_sg.id
  description = "Allows outbound Redis traffic from ECS tasks to ElastiCache security group."
}

resource aws_security_group_rule maskhub_ecs_egress_mes_old_server {
  type = "egress"
  from_port = 8081
  to_port = 8081
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  cidr_blocks = ["10.10.100.150/32"]
  description = "Allows ECS Tasks access to old MES container server"
}

resource aws_security_group_rule maskhub_ecs_egress_mes_new_server {
  type = "egress"
  from_port = 9095
  to_port = 9095
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  cidr_blocks = ["10.10.100.150/32"]
  description = "Allows ECS Tasks access to new MES container server"
}

resource aws_security_group_rule maskhub_ecs_egress_mes_other_server {
  type = "egress"
  from_port = 8085
  to_port = 8085
  protocol = "tcp"
  security_group_id = aws_security_group.maskhub_ecs_sg.id
  cidr_blocks = ["10.10.100.150/32"]
  description = "Allows ECS Tasks access to new MES container server"
}
