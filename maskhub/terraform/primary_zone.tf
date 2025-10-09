data aws_route53_zone primary {
  name = "psiquantum.com"
  private_zone = true
}

data aws_route53_zone lan_zone {
  name = "psiquantum.lan"
  private_zone = true
}
