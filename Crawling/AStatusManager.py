"""Persistent per-stage crawl status for FAQ, Priority, Thesis and Thesis OCR.

Call *_result only after the corresponding output file has been saved.
"""
import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from threading import RLock

import jdatetime


DEFAULT_STATUS_PATH = Path(
    r"/root/safavi/Crawling/data/status.json"
)


class CrawlStatus:
    STAGES = ("faq", "priority_bank", "thesis_bank", "ocr")
    STEP_TO_STAGE = {
        "faq": "faq", "priority": "priority_bank", "priority_bank": "priority_bank",
        "thesis": "thesis_bank", "thesis_bank": "thesis_bank", "ocr": "ocr"
    }

    def __init__(self, status_path=DEFAULT_STATUS_PATH, max_events=300):
        self.status_path = Path(status_path)
        self.max_events = max_events
        self._lock = RLock()
        self.data = self._empty_status()
        # Load the last status for readers; start() creates a fresh run.
        if self.status_path.is_file():
            try:
                with self.status_path.open("r", encoding="utf-8") as f:
                    saved = json.load(f)
                if isinstance(saved, dict):
                    self.data.update(saved)
                    for key in self.STAGES:
                        if isinstance(saved.get(key), dict):
                            defaults = self._empty_status()[key]
                            defaults.update(saved[key])
                            self.data[key] = defaults
                    for key in ("events", "files", "stage_errors"):
                        if not isinstance(self.data.get(key), list):
                            self.data[key] = []
            except (OSError, ValueError, TypeError):
                # Invalid previous file must not prevent a new crawl.
                self.data = self._empty_status()

    def _empty_status(self):
        def stage(**counts):
            return {
                "status": "Pending", "filename": None, "saved_at": None,
                "started_at": None, "finished_at": None, "error": None,
                **counts
            }

        return {
            "run_id": None, "status": "Idle", "current_step": None,
            "progress": 0, "started_at": None, "finished_at": None,
            "last_run": None,
            "faq": stage(qa_count=0, error_count=0),
            "priority_bank": stage(count=0, new_count=0, error_count=0),
            "thesis_bank": stage(count=0, new_count=0, error_count=0),
            "ocr": stage(processed_count=0, error_count=0),
            "files": [], "events": [], "stage_errors": [], "error": None
        }

    def _now(self):
        now = datetime.now()
        return {
            "gregorian": now.strftime("%Y-%m-%d %H:%M:%S"),
            "jalali": jdatetime.datetime.fromgregorian(datetime=now).strftime(
                "%Y/%m/%d - ساعت %H:%M:%S"
            )
        }

    def _save(self):
        self.status_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.status_path.with_suffix(self.status_path.suffix + ".tmp")
        with temp_path.open("w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=4, default=str)
        os.replace(temp_path, self.status_path)

    def _add_event(self, message, level="INFO", step=None, details=None):
        event = {
            "time": self._now()["gregorian"], "level": level.upper(),
            "step": step or self.data.get("current_step"), "message": str(message)
        }
        if details is not None:
            event["details"] = details
        self.data["events"].append(event)
        self.data["events"] = self.data["events"][-self.max_events:]

    def _stage_key(self, step):
        return self.STEP_TO_STAGE.get(step)

    def start(self):
        with self._lock:
            self.data = self._empty_status()
            self.data["run_id"] = uuid.uuid4().hex
            self.data["status"] = "Running"
            self.data["started_at"] = self._now()
            self._add_event("فرایند استخراج اطلاعات آغاز شد.", step="start")
            self._save()

    def set_step(self, step, message=None, progress=None):
        with self._lock:
            self.data["current_step"] = step
            if progress is not None:
                self.data["progress"] = max(0, min(100, progress))
            stage_key = self._stage_key(step)
            if stage_key:
                stage = self.data[stage_key]
                if stage["status"] == "Pending":
                    stage["status"] = "Running"
                    stage["started_at"] = self._now()
            if message:
                self._add_event(message, step=step)
            self._save()

    def set_stage(self, stage, message=None, progress=None):
        self.set_step(step=stage, message=message, progress=progress)

    def log(self, message, level="INFO", step=None, details=None):
        with self._lock:
            self._add_event(message, level, step, details)
            self._save()

    def add_file(self, filename):
        with self._lock:
            if filename:
                name = str(filename)
                if name not in self.data["files"]:
                    self.data["files"].append(name)
                self._save()

    def _record_result(self, stage_key, counts, filename, message, success=True):
        with self._lock:
            stage = self.data[stage_key]
            stage.update(counts)
            stage["status"] = "Success" if success else "PartialSuccess"
            now = self._now()
            stage["finished_at"] = now
            if filename is not None:
                stage["filename"] = str(filename)
                stage["saved_at"] = now
                if str(filename) not in self.data["files"]:
                    self.data["files"].append(str(filename))
            self._add_event(message, level="SUCCESS" if success else "WARNING", step=stage_key)
            self._save()

    def faq_result(self, qa_count, error_count=0, filename=None, success=True):
        self._record_result(
            "faq", {"qa_count": qa_count, "error_count": error_count}, filename,
            f"سوالات متداول ذخیره شد؛ تعداد: {qa_count}، خطا: {error_count}، فایل: {filename or 'اعلام نشده'}",
            success
        )

    def priority_result(self, count, new_count=0, error_count=0, filename=None, success=True):
        self._record_result(
            "priority_bank", {"count": count, "new_count": new_count, "error_count": error_count},
            filename,
            f"فراخوان‌های پژوهشی تکمیل شد؛ کل: {count}، جدید: {new_count}، فایل: {filename or 'اعلام نشده'}",
            success
        )

    def thesis_result(self, count, new_count=0, error_count=0, filename=None, success=True):
        self._record_result(
            "thesis_bank", {"count": count, "new_count": new_count, "error_count": error_count},
            filename,
            f"کراول پایان‌نامه‌ها تکمیل شد؛ کل: {count}، جدید: {new_count}، فایل اولیه: {filename or 'اعلام نشده'}",
            success
        )

    def ocr_result(self, processed_count, error_count=0, filename=None, success=True):
        self._record_result(
            "ocr", {"processed_count": processed_count, "error_count": error_count},
            filename,
            f"OCR پایان‌نامه‌ها تکمیل شد؛ پردازش‌شده: {processed_count}، خطا: {error_count}، فایل جدید: {filename or 'اعلام نشده'}",
            success
        )

    def stage_error(self, step, error, fatal=False):
        """Record a stage error without erasing already saved stage results.

        fatal=True marks the stage Failed; caller must still raise if the run
        should stop. Nonfatal errors mark an unfinished stage PartialSuccess.
        """
        with self._lock:
            key = self._stage_key(step)
            now = self._now()
            item = {"step": step, "message": str(error), "time": now["gregorian"]}
            self.data["stage_errors"].append(item)
            if key:
                stage = self.data[key]
                stage["error"] = str(error)
                if fatal:
                    stage["status"] = "Failed"
                    stage["finished_at"] = now
                elif stage["status"] in ("Pending", "Running", "Success"):
                    stage["status"] = "PartialSuccess"
            self._add_event(f"خطا در مرحله {step}: {error}", level="ERROR", step=step)
            self._save()

    def _complete(self, overall_status, message, error=None, step=None):
        now = self._now()
        self.data["status"] = overall_status
        self.data["finished_at"] = now
        self.data["last_run"] = now
        self.data["current_step"] = "completed" if overall_status == "Success" else (step or self.data.get("current_step"))
        if overall_status == "Success":
            self.data["progress"] = 100
            self.data["error"] = None
        elif error is not None:
            self.data["error"] = {"step": step or self.data.get("current_step"), "message": str(error)}
        self._add_event(message, level="SUCCESS" if overall_status == "Success" else "ERROR", step=step or self.data["current_step"])
        self._save()

    def finish(self):
        with self._lock:
            stages = [self.data[k]["status"] for k in self.STAGES]
            if all(s == "Success" for s in stages) and not self.data["stage_errors"]:
                self._complete("Success", "فرایند استخراج اطلاعات با موفقیت تکمیل شد.", step="completed")
            elif any(s in ("Success", "PartialSuccess") for s in stages):
                self._complete("PartialSuccess", "اجرای برنامه پایان یافت، اما همه مراحل موفق نبودند.")
            else:
                self._complete("Failed", "اجرای برنامه بدون تکمیل موفق هیچ مرحله‌ای پایان یافت.")

    def partial_finish(self, message="فرایند با موفقیت نسبی پایان یافت.", error=None, step=None):
        with self._lock:
            self._complete("PartialSuccess", message, error=error, step=step)

    def fail(self, error, step=None):
        with self._lock:
            current = step or self.data.get("current_step")
            key = self._stage_key(current)
            if key and self.data[key]["status"] != "Success":
                self.data[key]["status"] = "Failed"
                self.data[key]["error"] = str(error)
                self.data[key]["finished_at"] = self._now()
            completed = any(
                self.data[k]["status"] in ("Success", "PartialSuccess") for k in self.STAGES
            )
            overall = "PartialSuccess" if completed else "Failed"
            self._complete(overall, f"اجرای crawler با خطا متوقف شد: {error}", error=error, step=current)


status = CrawlStatus()
