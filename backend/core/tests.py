from django.conf import settings
from django.db import connection
from django.test import SimpleTestCase, TestCase


class HealthEndpointTests(SimpleTestCase):
    def test_health_endpoint_returns_only_static_status(self):
        response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_health_endpoint_does_not_allow_other_methods(self):
        response = self.client.post("/api/health/")

        self.assertEqual(response.status_code, 405)


class TestDatabaseIsolationTests(TestCase):
    def test_database_is_separate_from_the_application_database(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            current_database = cursor.fetchone()[0]

        self.assertEqual(current_database, settings.POSTGRES_TEST_DATABASE_NAME)
        self.assertNotEqual(current_database, settings.POSTGRES_DATABASE_NAME)

