import unittest
import os
import re

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

class TestConfigAndVersion(unittest.TestCase):

    def test_semantic_version_format(self):
        """Rule: Version must strictly follow x.y.z semantic versioning rules."""
        version_file = os.path.join(ROOT_DIR, 'VERSION')
        self.assertTrue(os.path.isfile(version_file), "VERSION file must exist at repository root")
        
        with open(version_file, 'r', encoding='utf-8') as f:
            version = f.read().strip()
            
        semver_regex = r'^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$'
        self.assertRegex(
            version, 
            semver_regex, 
            f"Version '{version}' does not follow semantic versioning rule x.y.z (e.g. 1.0.0)"
        )

    def test_database_init_sql_integrity(self):
        """Verify database/init.sql defines core tables, hypertables, and PostGIS geometry."""
        sql_file = os.path.join(ROOT_DIR, 'database', 'init.sql')
        self.assertTrue(os.path.isfile(sql_file), "database/init.sql must exist")
        
        with open(sql_file, 'r', encoding='utf-8') as f:
            content = f.read()
            
        self.assertIn("CREATE EXTENSION IF NOT EXISTS timescaledb", content)
        self.assertIn("CREATE EXTENSION IF NOT EXISTS postgis", content)
        self.assertIn("monitoring_stations", content)
        self.assertIn("environmental_metrics", content)
        self.assertIn("create_hypertable", content)

    def test_docker_compose_structure(self):
        """Verify docker-compose.yml defines db, etl, dashboard, and nginx services."""
        compose_file = os.path.join(ROOT_DIR, 'docker-compose.yml')
        self.assertTrue(os.path.isfile(compose_file), "docker-compose.yml must exist")
        
        with open(compose_file, 'r', encoding='utf-8') as f:
            content = f.read()
            
        for service in ['db:', 'etl:', 'dashboard:', 'nginx:']:
            self.assertIn(service, content, f"Service {service} missing from docker-compose.yml")

    def test_env_example_keys(self):
        """Verify .env.example contains essential environment variable keys."""
        env_file = os.path.join(ROOT_DIR, '.env.example')
        self.assertTrue(os.path.isfile(env_file), ".env.example must exist")
        
        with open(env_file, 'r', encoding='utf-8') as f:
            content = f.read()
            
        required_keys = [
            "POSTGRES_DB",
            "POSTGRES_USER",
            "POSTGRES_PASSWORD",
            "DB_HOST",
            "ALERT_AQI_THRESHOLD"
        ]
        for key in required_keys:
            self.assertIn(key, content, f"Key {key} missing from .env.example")


if __name__ == "__main__":
    unittest.main()
