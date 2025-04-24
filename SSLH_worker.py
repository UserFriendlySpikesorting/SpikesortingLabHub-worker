import json, time, os, requests, logging
import importlib
import urllib3
import runthepipe

# Suppress SSL warnings for self-signed certificates
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Load configuration from JSON file
def load_config(path:str="SSLH_worker.json")->(dict,str):
    try:
        with open(path) as f:
            conf = json.load(f)
    except BaseException as e:
        return f'Cannot load configuration from the file `{path}`: {e}'
    x = runthepipe.check_schema_an_enry(conf,{
    "*SERVER"      : str,
    "*SSH_KEY"     : str,
    "*NAS"         : str,
    "*LOCAL"       : str,
    "*TIMEOUT"     : int,
    "*API_TOKEN"   : str,
    "*VERIFY_SSL"  : str,
    "*JOB_SAVE"    : bool

    })
    if x == 0: return conf
    return x
        
        

# Set up logging to stdout with timestamps and log levels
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
def mark_status(api_url, headers, step_id, status, verify, timeout):
    requests.post(
        f"{api_url}/status/",  # Endpoint from urls.py
        headers=headers,
        json={"step_id": step_id, "status": status},
        verify=verify,
        timeout=timeout
    )


# Dynamically load and execute the function from runthepipe
def import_a_function(name:str):
    try:        
        fn = getattr(runthepipe, name)
    except AttributeError:
        raise ValueError(f"[Worker] Step `{step_name}` not found in `{STEP_MODULE}`")
    return fn

def process_step(step_name, job):
    pass

def run_the_job(job):
    pass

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
                # Fetch the next job from the server
                res = requests.get(f"{api_url}/next-job/", headers=headers, verify=VERIFY_SSL, timeout=timeout)
                if res.status_code == 200:
                    job = res.json()
                    job_id = job["job_id"]
                    job_steps = job.get("job_steps", [])

                    log(f"\n[Worker] Fetched Job {job_id} from API")

                    if config.get("JOB_SAVE", True):
                        save_pipeline_json(pipeline_dir, job_id, job)

                    for step in job_steps:
                        step_name = step["function"]
                        step_id = step["identifier"]
                        log(f"[Worker] Running step: {step_name}")

                        # Mark step as running
                        mark_status(api_url, headers, step_id, "running", VERIFY_SSL, timeout)

                        try:
                            process_step(step_name, job)

                            # Mark step as completed
                            mark_status(api_url, headers, step_id, "completed", VERIFY_SSL, timeout)

                        except KeyboardInterrupt:
                            log(f"\n[Worker] Step `{step_name}` interrupted. Marking step as failed.")
                            mark_status(api_url, headers, step_id, "failed", VERIFY_SSL, timeout)
                            raise

                        except Exception as step_err:
                            log(f"[Worker] Step `{step_name}` failed: {step_err}")
                            mark_status(api_url, headers, step_id, "failed", VERIFY_SSL, timeout)
                            break  # stop executing further steps

                    job_id = None  # Reset job ID after completion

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
            log(f"[Worker] Current job {job_id} may be incomplete. Backend will handle recovery.")
        log("[Worker] Exiting gracefully.")

if __name__ == "__main__":
    # main()
    print(load_config())
