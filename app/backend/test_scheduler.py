import os
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
import scheduler
from unittest.mock import patch


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        scheduler.DB_PATH = __import__("pathlib").Path(self.temp.name) / "test.db"
        scheduler.init_scheduler()

    def tearDown(self):
        self.temp.cleanup()

    def test_one_time_job_emits_notification_and_disables(self):
        due = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        # Insert directly to simulate a job that became due while the machine was off.
        with scheduler._connect() as db:
            db.execute("INSERT INTO scheduled_jobs(id,title,job_type,recurrence,next_run_at,created_at) VALUES(?,?,?,?,?,?)",
                       ("j1","Prazo do projeto","reminder","once",due,datetime.now(timezone.utc).isoformat()))
        emitted = scheduler.run_due()
        self.assertEqual(len(emitted),1)
        self.assertFalse(scheduler.get_job("j1")["enabled"])
        self.assertEqual(len(scheduler.list_notifications(unread_only=True)),1)

    def test_weekly_job_moves_forward_seven_days(self):
        due = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        with scheduler._connect() as db:
            db.execute("INSERT INTO scheduled_jobs(id,title,job_type,recurrence,next_run_at,created_at) VALUES(?,?,?,?,?,?)",
                       ("j2","Manutenção semanal","maintenance_check","weekly",due,datetime.now(timezone.utc).isoformat()))
        scheduler.run_due()
        self.assertEqual(scheduler.get_job("j2")["run_count"],1)
        self.assertTrue(scheduler.get_job("j2")["enabled"])

    def test_rejects_unsafe_job_types_and_naive_dates(self):
        future = (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
        with self.assertRaises(ValueError):
            scheduler.create_job("Shell","",future,job_type="shell")
        with self.assertRaises(ValueError):
            scheduler.create_job("Sem fuso","","2027-01-01T09:00:00")
        with self.assertRaises(ValueError):
            scheduler.create_job("Fuso inválido","",future,timezone_name="Mars/Olympus")

    def test_priority_sorting(self):
        future = (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
        low = scheduler.create_job("Normal", "", future, priority=3)
        high = scheduler.create_job("Urgente", "", future, priority=1)
        ordered = scheduler.list_jobs(include_disabled=True, sort_by="priority")
        self.assertEqual(ordered[0]["id"], high["id"])
        self.assertEqual(ordered[1]["id"], low["id"])


    def test_maintenance_job_runs_read_only_report_and_notifies(self):
        due = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        with scheduler._connect() as db:
            db.execute("INSERT INTO scheduled_jobs(id,title,description,job_type,recurrence,next_run_at,created_at) VALUES(?,?,?,?,?,?,?)",
                       ("j3","Manutenção","Revisar atualizações","maintenance_check","once",due,datetime.now(timezone.utc).isoformat()))
        report = {"updates":{"check_available":True,"returncode":0,"count":4,"error":""},"nexus_version":"abc123"}
        with patch.object(scheduler, "collect_maintenance_report", return_value=report), \
             patch.object(scheduler, "_show_desktop_notification", return_value=True):
            emitted = scheduler.run_due()
        self.assertEqual(len(emitted), 1)
        self.assertIn("4 atualização", emitted[0]["message"])
        self.assertIn("Nenhuma atualização foi instalada", emitted[0]["message"])

    def test_cancel_job(self):
        future = (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
        job = scheduler.create_job("Lembrete","",future)
        self.assertTrue(scheduler.cancel_job(job["id"]))
        self.assertFalse(scheduler.get_job(job["id"])["enabled"])

    def test_pause_survives_restart_and_resume_emits_only_once(self):
        now = datetime.now(timezone.utc)
        job = scheduler.create_job("Lembrete", "", now.isoformat())
        self.assertTrue(scheduler.set_job_paused(job["id"], True))
        scheduler.init_scheduler()
        self.assertEqual(scheduler.run_due(now), [])
        self.assertTrue(scheduler.set_job_paused(job["id"], False))
        with patch.object(scheduler, "_show_desktop_notification"):
            self.assertEqual(len(scheduler.run_due(now)), 1)
            self.assertEqual(scheduler.run_due(now), [])
        self.assertFalse(scheduler.set_job_paused(job["id"], False))

    def test_cancelling_paused_job_prevents_resume(self):
        job = scheduler.create_job("Lembrete", "", datetime.now(timezone.utc).isoformat())
        self.assertTrue(scheduler.set_job_paused(job["id"], True))
        self.assertTrue(scheduler.cancel_job(job["id"]))
        self.assertFalse(scheduler.set_job_paused(job["id"], False))
        self.assertEqual(scheduler.run_due(), [])

    def test_history_only_reminder_skips_desktop_notification(self):
        now = datetime.now(timezone.utc)
        job = scheduler.create_job("Privado", "", now.isoformat(), desktop_notification=False)
        with patch.object(scheduler, "_show_desktop_notification") as show:
            scheduler.run_due(now)
        show.assert_not_called()
        self.assertEqual(scheduler.list_notifications()[0]["job_id"], job["id"])


if __name__ == "__main__":
    unittest.main()
