resource aws_lb maskhub_load_balancer {
  name = "maskhub-load-balancer-${var.environment}"
  internal = true
  load_balancer_type = "application"
  client_keep_alive = 300
  idle_timeout = var.request_shutdown_timeout
  subnets = [data.aws_subnet.private_main_2a.id, data.aws_subnet.private_main_2b.id]
  security_groups = [aws_security_group.maskhub_load_balancer_sg.id]

  enable_deletion_protection = true

  access_logs {
    bucket  = aws_s3_bucket.alb_logs.bucket
    prefix  = "alb-access-logs"
    enabled = true
  }

  connection_logs {
    bucket  = aws_s3_bucket.alb_logs.bucket
    prefix  = "alb-connection-logs"
    enabled = true
  }
}

resource aws_lb_target_group maskhub_alb_tg {
    name = "maskhub-alb-tg-${var.environment}"
    port = "5000"
    protocol = "HTTP"
    target_type = "ip"
    vpc_id = "vpc-49ce722e"

    health_check {
      path = "/health"
      port = 5000
      protocol = "HTTP"
      healthy_threshold = 2
      unhealthy_threshold = 2
      timeout = 5
      interval = 10
      enabled = true
      matcher = "200"
    }
}

resource aws_lb_listener maskhub_alb_listener_http {
  load_balancer_arn = aws_lb.maskhub_load_balancer.arn
  port = 80
  protocol = "HTTP"
  default_action {
    type = "redirect"
    
    redirect {
        port = "443"
        protocol = "HTTPS"
        status_code = "HTTP_301"
    }
  }
}

resource aws_lb_listener maskhub_alb_listener_https {
    load_balancer_arn = aws_lb.maskhub_load_balancer.arn
    port = "443"
    protocol = "HTTPS"
    ssl_policy = "ELBSecurityPolicy-TLS13-1-2-2021-06"
    certificate_arn = "arn:aws:acm:us-west-2:386907340246:certificate/da322787-e0d3-4483-8601-d6d0fa64565f"
    default_action {
        type = "forward"
        target_group_arn = aws_lb_target_group.maskhub_alb_tg.arn
    }
}

resource aws_route53_record maskhub_primary_dns {
    zone_id = data.aws_route53_zone.primary.zone_id
    name = var.primary_dns_url
    type = "A"

    alias {
        name = aws_lb.maskhub_load_balancer.dns_name
        zone_id = aws_lb.maskhub_load_balancer.zone_id
        evaluate_target_health = true
    }
}