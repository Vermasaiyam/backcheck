# One private machine in the customer's AWS account. Nothing can connect in from the internet:
# people reach the dashboard through AWS Session Manager (see README).
terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.0" }
  }
}

provider "aws" {
  region = var.region
}

variable "region" {
  type    = string
  default = "ap-south-1"
}

variable "api_image" {
  type        = string
  description = "ECR image built from ./Dockerfile"
}

variable "web_image" {
  type        = string
  description = "ECR image built from ./web/Dockerfile"
}

variable "secret_parameter" {
  type        = string
  description = "Name of a SecureString SSM parameter you created, used as the password and API token"
  default     = "/backcheck/secret"
}

data "aws_ssm_parameter" "ami" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

data "aws_caller_identity" "current" {}

data "aws_vpc" "default" {
  default = true
}

resource "aws_security_group" "backcheck" {
  name_prefix = "backcheck-"
  vpc_id      = data.aws_vpc.default.id
  # No ingress rules at all.
  egress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_iam_role" "backcheck" {
  name_prefix = "backcheck-"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy_attachment" "backcheck" {
  for_each = toset(["AmazonSSMManagedInstanceCore", "AmazonEC2ContainerRegistryReadOnly"])

  role       = aws_iam_role.backcheck.name
  policy_arn = "arn:aws:iam::aws:policy/${each.value}"
}

resource "aws_iam_role_policy" "secret" {
  role = aws_iam_role.backcheck.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "ssm:GetParameter"
      Resource = "arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter${var.secret_parameter}"
    }]
  })
}

resource "aws_iam_instance_profile" "backcheck" {
  role = aws_iam_role.backcheck.name
}

resource "aws_instance" "backcheck" {
  ami                    = data.aws_ssm_parameter.ami.value
  instance_type          = "t3.small"
  iam_instance_profile   = aws_iam_instance_profile.backcheck.name
  vpc_security_group_ids = [aws_security_group.backcheck.id]

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    encrypted = true
  }

  # The secret is read on the machine, so it never appears in this file or in Terraform state.
  user_data = <<-SCRIPT
    #!/bin/bash
    set -euo pipefail
    dnf install -y docker
    systemctl enable --now docker
    aws ecr get-login-password --region ${var.region} | docker login -u AWS --password-stdin ${split("/", var.api_image)[0]}
    secret=$(aws ssm get-parameter --region ${var.region} --name ${var.secret_parameter} --with-decryption --query Parameter.Value --output text)
    docker network create backcheck
    docker run -d --restart=always --name api --network backcheck -v backcheck:/data -e BACKCHECK_TOKEN="$secret" ${var.api_image}
    docker run -d --restart=always --name web --network backcheck -p 127.0.0.1:3000:3000 \
      -e BACKCHECK_API=http://api:8000 -e BACKCHECK_TOKEN="$secret" -e BACKCHECK_PASSWORD="$secret" ${var.web_image}
  SCRIPT

  tags = { Name = "backcheck" }
}

output "instance_id" {
  value = aws_instance.backcheck.id
}
