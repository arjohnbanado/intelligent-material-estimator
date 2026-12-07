"""Session lifecycle tests; no production credentials or token values are logged."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from datetime import UTC

import jwt
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from config import settings
from database import Base, engine
from models.auth_session import AuthSession, RefreshToken
from models.user import User
from services import token_service as tokens
from tests import test_cookie_auth


class RotationTests(unittest.TestCase):
    def setUp(self):
        fixture = test_cookie_auth.CookieAuthTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.client, self.engine = fixture.client, fixture.engine
        self.login = fixture.login
        self.assertEqual(self.login().status_code, 204)
        self.first = self.client.cookies["specplan_refresh"]
        self.now = tokens.utcnow()

    def refresh(self, raw):
        return self.client.post("/api/auth/refresh", headers={
            "X-Requested-With": "SpecPlan", "Cookie": "specplan_refresh=" + raw})

    def test_idempotent_grace_sliding_expiry_and_late_reuse(self):
        self.login()
        independent = self.client.cookies["specplan_refresh"]
        rotated = self.now + timedelta(days=1)
        with patch.object(tokens, "utcnow", return_value=rotated):
            pair = self.refresh(self.first).cookies
        with patch.object(tokens, "utcnow", return_value=rotated + timedelta(seconds=4)):
            replay = self.refresh(self.first).cookies
            self.assertEqual(dict(pair), dict(replay))
        claims = jwt.decode(pair["specplan_session"], settings.jwt_secret_key.get_secret_value(),
                            algorithms=["HS256"], options={"verify_iat": False})
        self.assertEqual(claims["exp"] - claims["iat"], settings.jwt_access_token_expire_minutes * 60)
        with Session(self.engine) as db:
            child = db.scalar(select(RefreshToken).where(RefreshToken.digest == tokens.digest(pair["specplan_refresh"])))
            self.assertEqual(child.expires_at, rotated + timedelta(days=settings.refresh_token_days))
            self.assertEqual(db.scalar(select(func.count()).select_from(RefreshToken)), 3)
        with patch.object(tokens, "utcnow", return_value=rotated + timedelta(seconds=5)):
            self.assertEqual(self.refresh(self.first).status_code, 401)
            self.assertEqual(self.refresh(pair["specplan_refresh"]).status_code, 401)
            self.assertEqual(self.refresh(independent).status_code, 204)

    def test_only_immediate_predecessor_and_no_grace_after_logout(self):
        second = self.refresh(self.first).cookies["specplan_refresh"]
        third = self.refresh(second).cookies["specplan_refresh"]
        self.assertEqual(self.refresh(self.first).status_code, 401)
        self.assertEqual(self.refresh(second).cookies["specplan_refresh"], third)
        self.client.post("/api/auth/logout", headers={"X-Requested-With": "SpecPlan"})
        self.assertEqual(self.refresh(second).status_code, 401)
        self.assertEqual(self.refresh(third).status_code, 401)

    def test_expired_token_and_inactive_session(self):
        with Session(self.engine) as db:
            record = db.scalar(select(RefreshToken))
            record.expires_at = self.now
            db.commit()
        self.assertEqual(self.refresh(self.first).status_code, 401)
        self.login()
        new = self.client.cookies["specplan_refresh"]
        with patch.object(tokens, "utcnow", return_value=self.now + timedelta(days=2)):
            rotated = self.refresh(new).cookies["specplan_refresh"]
        with patch.object(tokens, "utcnow", return_value=self.now + timedelta(days=3, minutes=1)):
            self.assertEqual(self.refresh(rotated).status_code, 401)

    def test_expired_access_can_renew_and_logout_without_refresh_cookie_revokes(self):
        claims = jwt.decode(self.client.cookies["specplan_session"], settings.jwt_secret_key.get_secret_value(),
                            algorithms=["HS256"])
        claims["exp"] = int(self.now.replace(tzinfo=UTC).timestamp()) - 1
        expired = jwt.encode(claims, settings.jwt_secret_key.get_secret_value(), algorithm="HS256")
        self.assertEqual(self.client.get("/api/auth/session", headers={
            "Cookie": "specplan_session=" + expired}).status_code, 401)
        new_token = self.refresh(self.first).cookies["specplan_refresh"]
        self.assertEqual(self.client.get("/api/auth/session").status_code, 200)
        access = self.client.cookies["specplan_session"]
        self.client.post("/api/auth/logout", headers={"X-Requested-With": "SpecPlan",
                                                     "Cookie": "specplan_session=" + access})
        self.assertEqual(self.refresh(new_token).status_code, 401)

    def test_grace_cannot_bypass_expiration_or_inactivity(self):
        self.refresh(self.first)
        with Session(self.engine) as db:
            old = db.scalar(select(RefreshToken).where(RefreshToken.digest == tokens.digest(self.first)))
            old.expires_at = self.now
            db.commit()
        self.assertEqual(self.refresh(self.first).status_code, 401)
        with Session(self.engine) as db:
            old = db.scalar(select(RefreshToken).where(RefreshToken.digest == tokens.digest(self.first)))
            old.expires_at = self.now + timedelta(days=1)
            db.scalar(select(AuthSession)).last_activity_at = self.now - timedelta(days=3)
            db.commit()
        self.assertEqual(self.refresh(self.first).status_code, 401)

    def test_only_successful_foreground_requests_touch_activity(self):
        old = self.now - timedelta(hours=2)
        with Session(self.engine) as db:
            db.scalar(select(AuthSession)).last_activity_at = old
            db.commit()
        def activity():
            with Session(self.engine) as db:
                return db.scalar(select(AuthSession.last_activity_at))
        header = {"X-SpecPlan-Activity": "1"}
        self.client.get("/api/auth/session", headers=header)
        self.client.get("/api/projects")
        self.client.get("/api/projects/" + str(uuid4()), headers=header)
        self.assertEqual(activity(), old)
        self.client.get("/api/projects", headers=header)
        updated = activity()
        self.assertGreater(updated, old)
        self.client.get("/api/projects", headers=header)
        self.assertEqual(activity(), updated)


@unittest.skipUnless(os.getenv("TEST_POSTGRES_ROTATION") == "1", "requires PostgreSQL test schema")
class ConcurrentRotationTest(unittest.TestCase):
    def test_parallel_refresh_returns_same_pair(self):
        self.addCleanup(engine.dispose)
        schema = "rotation_test_" + uuid4().hex
        with engine.begin() as conn:
            conn.execute(CreateSchema(schema))
        def cleanup():
            with engine.begin() as conn:
                conn.execute(DropSchema(schema, cascade=True))
        self.addCleanup(cleanup)
        isolated = engine.execution_options(schema_translate_map={None: schema})
        Base.metadata.create_all(isolated)
        with Session(isolated) as db:
            user = User(name="Test", company="Test", email="test@example.com", password_hash="unused")
            db.add(user)
            db.flush()
            initial = tokens.start(db, user)
        barrier = Barrier(4)
        def rotate(_):
            with Session(isolated) as db:
                barrier.wait(timeout=10)
                result = tokens.rotate(db, initial.refresh)
                return result.access, result.refresh
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(len(set(pool.map(rotate, range(4)))), 1)
        with Session(isolated) as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(RefreshToken)), 2)
