"""Load test (section 8): locust -f locustfile.py --headless -u 100 -r 20 -t 1m -H http://127.0.0.1:8010"""

import random

from locust import HttpUser, between, task


class Listener(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        self.albums = [a["album"]["id"] for a in self.client.get("/api/v1/charts?size=50").json()]

    @task(5)
    def album(self):
        self.client.get(f"/api/v1/albums/{random.choice(self.albums)}", name="/albums/{id}")

    @task(2)
    def chart(self):
        self.client.get("/api/v1/charts")

    @task(1)
    def snapshot(self):
        self.client.get("/api/v1/snapshot")
