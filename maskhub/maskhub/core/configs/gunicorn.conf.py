import multiprocessing
import os

accesslog = "-"
bind = "0.0.0.0:5000"
capture_output = True
disable_redirect_access_to_syslog = True
errorlog = "-"
keepalive = 315
limit_request_line = 8190
loglevel = "info"
max_requests = 1000
reload = os.getenv("MASKHUB_APP_RELOAD", "False").lower() == "true"
reload_extra_files = ["/app/.env", ".env"] if reload else []
threads = int(os.getenv("MASKHUB_THREADS_PER_WORKER", 1))
timeout = 300
workers = int(os.getenv("MASKHUB_WORKERS", (max(1, multiprocessing.cpu_count() - 1))))
