terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
      version = "5.87.0"
    }
  }
  backend http {
  }
}

provider aws {
  region = "us-west-2"

  default_tags {
    tags = {
      Name = "maskhub"
      Department = "software"
      application = "maskhub"
      repo = "https://gitlab.psiquantum.com/hardware/tm/maskhub"
      owner = "ebasora"
    }
  }
}
