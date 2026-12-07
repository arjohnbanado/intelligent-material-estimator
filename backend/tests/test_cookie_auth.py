import base64
import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from config import settings
from database import Base, get_db
from main import app
from models.user import User


class CookieAuthTest(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(settings, "drawing_storage_dir", Path(root)))
        self.engine = create_engine("sqlite://", poolclass=StaticPool,
                                    connect_args={"check_same_thread": False})

        @event.listens_for(self.engine, "connect")
        def register_uuid(connection, _):
            connection.create_function("gen_random_uuid", 0, lambda: uuid4().hex)

        Base.metadata.create_all(self.engine)

        def test_db():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = test_db
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.addCleanup(self.engine.dispose)
        self.client = TestClient(app, base_url="https://testserver")
        self.addCleanup(self.client.close)
        self.headers = {"X-Requested-With": "SpecPlan"}
        self.data = {"email": "test@example.com", "password": "Example1!"}
        created = self.client.post("/api/users", json={**self.data, "name": "Test", "company": "Co"})
        self.assertEqual(created.status_code, 201)
        self.user_id = created.json()["id"]

    def login(self):
        return self.client.post("/api/auth/login", headers=self.headers, json=self.data)

    def test_lifecycle(self):
        self.assertEqual(self.client.get("/api/auth/session").status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json=self.data).status_code, 403)
        response = self.login()
        self.assertEqual(response.status_code, 204)
        self.assertFalse(response.content)
        cookie = response.headers["set-cookie"].lower()
        for attribute in ("httponly", "samesite=lax", "path=/api", "max-age="):
            self.assertIn(attribute, cookie)
        self.assertEqual("secure" in cookie, settings.auth_cookie_secure)
        self.assertEqual(self.client.get("/api/auth/session").json(), {"name": "Test"})
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 403)
        self.assertEqual(self.client.post("/api/auth/logout", headers=self.headers).status_code, 204)
        self.assertEqual(self.client.get("/api/auth/session").status_code, 401)

    def test_legacy_hash_upgraded_only_on_success(self):
        digest = hashlib.pbkdf2_hmac("sha256", self.data["password"].encode(), b"legacy", 600000)
        legacy = "pbkdf2_sha256$600000$bGVnYWN5$" + base64.b64encode(digest).decode()
        with Session(self.engine) as db:
            user = db.scalar(select(User))
            user.password_hash = legacy
            db.commit()
            bad = self.client.post("/api/auth/login", headers=self.headers, json={**self.data, "password": "wrong"})
            self.assertEqual(bad.status_code, 401)
            self.assertEqual(user.password_hash, legacy)
            self.assertEqual(self.login().status_code, 204)
            db.refresh(user)
            self.assertTrue(user.password_hash.startswith("$argon2"))
            self.assertIsNotNone(user.last_login_at)
            user.is_active = False
            db.commit()
        self.assertEqual(self.client.get("/api/auth/session").status_code, 401)
        self.assertEqual(self.login().status_code, 401)

    def test_expired_session(self):
        past = datetime.now(timezone.utc) - timedelta(hours=1)
        expired = jwt.encode({"sub": self.user_id, "iat": past, "exp": past},
                             settings.jwt_secret_key.get_secret_value(), algorithm="HS256")
        self.client.cookies.set("specplan_session", expired)
        self.assertEqual(self.client.get("/api/auth/session").status_code, 401)
