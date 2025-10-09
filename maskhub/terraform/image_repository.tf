resource aws_ecr_repository maskhub_ecr_repo {
  count = var.deploy_image ? 1 : 0
  name = "maskhub"
  image_tag_mutability = "MUTABLE"
}
