import json, time, os, requests, logging
import importlib
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Load configuration
def load_config(path="SSLH_worker.json"):
    with open(path) as f:
        return json.load(f)

# Setup logging
def setup_logging(log_dir):
    os.makedirs(log_dir, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler()]
    )

# Utility to log messages
def log(msg, level="info"):
    getattr(logging, level)(msg)

# Utility to write job pipeline to file (optional) if we don't want to store it locally
def save_pipeline_json(pipeline_dir, job_id, data):
    os.makedirs(pipeline_dir, exist_ok=True)
    path = os.path.join(pipeline_dir, f"pipeline_{job_id}.json")
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

# REST status update call to mark job status 'completed' or 'failed'
def mark_status(api_url, headers, job_id, status, message, verify, timeout):
    
    requests.post(f"{api_url}/status/", headers=headers, json={
        "job_id": job_id,
        "status": status,
        "message": message
    }, verify=verify, timeout=timeout)

# Module to import for step functions
STEP_MODULE = "runthepipe3"
# Function to process each step
def process_step(step_name, job):
    try:
        module = importlib.import_module(STEP_MODULE)
        fn = getattr(module, step_name)
        return fn(job)
    except ImportError:
        raise ImportError(f"Step module `{STEP_MODULE}.py` could not be found or imported.")
    except AttributeError:
        raise ValueError(f"[Worker] Step `{step_name}` not found in `{STEP_MODULE}.py`")

# Worker loop
def main():
    config = load_config()
    setup_logging(config["LOCAL"])

    api_url = config["SERVER"]
    headers = {"Authorization": f"Token {config['API_TOKEN']}"}
    poll_interval = config.get("TIMEOUT", 10)
    timeout = config.get("TIMEOUT", 10)
    VERIFY_SSL = config.get("VERIFY_SSL", True)

    pipeline_dir = os.path.join(config["LOCAL"], "jobs")
    log_dir = os.path.join(config["LOCAL"], "logs")

    log("[Worker] Starting REST-based polling loop")

    job_id = None  # Track currently running job

    try:
        while True:
            try:
                res = requests.get(f"{api_url}/next-job/", headers=headers, verify=VERIFY_SSL, timeout=timeout)
                if res.status_code == 200:
                    job = res.json()
                    job_id = job["job_id"]
                    job_steps = job.get("job_steps", [])

                    log(f"\n[Worker] Fetched Job {job_id} from API")
                    if config.get("JOB_SAVE", True):
                        save_pipeline_json(pipeline_dir, job_id, job)

                    for idx, step_name in enumerate(job_steps):
                        log(f"[Worker] Running step: {step_name}")
                        mark_status(api_url, headers, job_id, idx, f"Started {step_name}", verify=VERIFY_SSL)

                        try:
                            process_step(step_name, job)
                            mark_status(api_url, headers, job_id, idx + 1, f"Completed {step_name}", verify=VERIFY_SSL)

                        except KeyboardInterrupt:
                            log(f"\n[Worker] Step `{step_name}` interrupted. Marking job as failed...")
                            mark_status(api_url, headers, job_id, -99, f"Worker interrupted during {step_name}", verify=VERIFY_SSL)
                            raise

                        except Exception as step_err:
                            log(f"[Worker] Step `{step_name}` failed: {step_err}")
                            mark_status(api_url, headers, job_id, -99, f"Step {step_name} failed: {step_err}", verify=VERIFY_SSL)
                            break
                    else:
                        mark_status(api_url, headers, job_id, 99, "Job completed successfully", verify=VERIFY_SSL)
                        log(f"[Worker] Job {job_id} completed")
                        job_id = None  # Reset after completion

                elif res.status_code == 204:
                    log("[Worker] No job found. Sleeping...")
                    time.sleep(poll_interval)
                else:
                    log(f"[Worker] API error: {res.status_code}")
                    time.sleep(5)

            except Exception as e:
                log(f"[Worker] General error: {e}")
                time.sleep(5)

    except KeyboardInterrupt:
        log("[Worker] Worker interrupted.")
        if job_id is not None:
            try:
                mark_status(api_url, headers, job_id, -99, "Worker interrupted. Marking job as failed.", verify=VERIFY_SSL)
                log(f"[Worker] Job {job_id} marked as failed.")
            except Exception as e:
                log(f"[Worker] Failed to update job status: {e}")
        log("[Worker] Exiting gracefully.")

if __name__ == "__main__":
    main()
