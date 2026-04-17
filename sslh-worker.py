import json,\
       time,\
       os,\
       sys,\
       logging,\
       importlib,\
       re
import requests

import urllib3

# importing sslh-cli
sslh = importlib.import_module("sslh-cli")

# Suppress SSL warnings for self-signed certificates
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Changing schema for a worker
# 1. it mast have job_id
if ">job_id" in sslh.JOB_CONFIG:
    del sslh.JOB_CONFIG[">job_id"]
sslh.JOB_CONFIG["*job_id"] = str
# 2. it mast have SI version to ensure server and worker have the same version of SI
if ">si" in sslh.JOB_CONFIG:
    del sslh.JOB_CONFIG[">si"]
sslh.JOB_CONFIG["*si"] = str
# 3. it mast set log level
if ">log_level" in sslh.JOB_CONFIG["*job_evn"]:
    del sslh.JOB_CONFIG["*job_evn"][">log_level"]
sslh.JOB_CONFIG["*job_evn"]["*log_level"] = str
# 4. it mast redirect logs to the NAS
if ">REDIRECT" in sslh.JOB_CONFIG["*job_evn"]:
    del sslh.JOB_CONFIG["*job_evn"][">REDIRECT"]
sslh.JOB_CONFIG["*job_evn"]["*REDIRECT"] = {
    "*log": str,
    "*out": str,
    "*err": str
}


# Load configuration from JSON file
def validate_config(conf: dict) -> (dict, str):
    x = sslh.check_schema_an_enry(
        conf,
        {
            "*SERVER"    : str,
            "*SSH_KEY"   : str,
            "*NAS"       : str,
            "*LOCAL"     : str,
            "*TIMEOUT"   : int,
            "*API_TOKEN" : str,
            "*VERIFY_SSL": (str, bool),
            "*JOB_SAVE"  : bool,
            ">dryrun"    : bool,
        }
    )
    if x == 0:
        return conf
    return x


# REST status update call to mark job status 'completed' or 'failed'
def status_updater(
        job_id : str,
        step_id: (str, None),
        status : str,
        api_url: str = "",
        headers: dict = {},
        verify : str = "",
        timeout: int = 10,
        **other
    ):
    requests.post(
        f"{api_url}/update-status/",  # Endpoint from urls.py
        headers = headers,
        json    = {"job_id": job_id, "step_id": step_id, "status": status},
        verify  = verify,
        timeout = timeout
    )


# Worker loop
def main(config: dict) -> int:
    api_url       = config["SERVER"]
    headers       = {"Authorization": f"Token {config['API_TOKEN']}"}
    poll_interval = config.get("TIMEOUT", 10)
    timeout       = config.get("TIMEOUT", 10)
    VERIFY_SSL    = config.get("VERIFY_SSL", True)
    dryrun        = config.get("dryrun", False)
    logging_level = config.get("logging_level","INFO")
    logging_level = eval(f'logging.{logging_level}')
    logging.basicConfig(
        level=logging_level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler()]
    )
    sys.stderr.write("[Worker] Starting REST-based polling loop\n")

    job_config = None  # Track currently running job

    try:
        while True:
            try:
                # Fetch the next job from the server
                # DB>>
                logging.debug(headers)
                # <<DB
                res = requests.get(
                    f"{api_url}/next-job/",
                    headers=headers,
                    verify=VERIFY_SSL,
                    timeout=timeout,
                )
                if res.status_code == 200:
                    # DB>>
                    logging.debug(f"res is {res}")
                    logging.debug(f"res.text = {repr(res.content)}")
                    # <<DB

                    job_config = res.json()
                    # DB>>
                    logging.debug("res.json is passed")
                    # <<DB
                    if dryrun:
                        sys.stderr.write(f"\n[Worker] Fetched Job from API\n")
                        sys.stderr.write(
                            f"\n[Worker] Received:\n{json.dumps(job_config, indent=4)}\n"
                        )
                    else:
                        sys.stderr.write(f"\n[Worker] Fetched Job from API\n")
                    x = sslh.run_the_job(
                        config,
                        job_config,
                        api={
                            "api_url"       : api_url,
                            "headers"       : headers,
                            "verify"        : VERIFY_SSL,
                            "status_updater": status_updater,
                        },
                    )

                    logging.basicConfig(
                        level=logging_level,
                        format="%(asctime)s [%(levelname)s] %(message)s",
                        handlers=[logging.StreamHandler()]
                    )

                    logging.debug(f"run_the_job returned: {x}")
                    if x != 0:
                        sys.stderr.write("[Worker] Job failed\n")
                    else:
                        sys.stderr.write("[Worker] Finished job...\n")
                        job_config = None
                        time.sleep(poll_interval)

                elif res.status_code == 204:
                    sys.stderr.write("[Worker] No job found. Sleeping...\n")
                    time.sleep(poll_interval)

                else:
                    sys.stderr.write(f"[Worker] API error: {res.status_code}\n")
                    sys.stderr.write(
                        f"[Worker] Response body: {repr(res.text[:200])}\n"
                    )
                    time.sleep(5)

            except Exception as e:
                sys.stderr.write(f"[Worker] General error: {e}\n")
                time.sleep(5)

    except KeyboardInterrupt:
        sys.stderr.write("[Worker] Worker interrupted.\n")
        if job_config is not None:
            sys.stderr.write(
                f"[Worker] Current job {job_config} may be incomplete. Backend will handle recovery.\n"
            )
        sys.stderr.write("[Worker] Exiting gracefully.\n")
    return 0


def laucher() -> int:
    default_config = {
        "LOCAL"     : "/local/sslh-worker/testworkspace",
        "NAS"       : "/local/sslh-worker/nas",
        "SERVER"    : "localhost:8000/job-queue",
        "TIMEOUT"   : 10,
        "API_TOKEN" : "",
        "VERIFY_SSL": False,
        "SSH_KEY"   : "",
        "JOB_SAVE"  : False,
        "dryrun"    : False
    }

    from optparse import OptionParser

    oprs = OptionParser("USAGE: %prog [options]")
    oprs.add_option(
        "-c",
        "--configuration-file",
        dest="config_path",
        default=None,
        type="str",
        help="sets a path to the worker configuration (default None)"
    )
    oprs.add_option(
        "-L",
        "--local",
        dest="LOCAL",
        default=None,
        type="str",
        help="path to local working directory (default `{}`)".format(
            default_config["LOCAL"]
        )
    )
    oprs.add_option(
        "-N",
        "--NAS",
        dest="NAS",
        default=None,
        type="str",
        help="path to NAS (default `{}`)".format(default_config["NAS"])
    )
    oprs.add_option(
        "-U",
        "--server-url",
        dest="SERVER",
        default=None,
        type="str",
        help="server URL (default `{}`)".format(default_config["SERVER"])
    )
    oprs.add_option(
        "-T",
        "--timeout",
        dest="TIMEOUT",
        default=None,
        type="int",
        help="timeout between server requests (default `{}`)".format(
            default_config["TIMEOUT"]
        )
    )
    oprs.add_option(
        "-A",
        "--API-token",
        dest="API_TOKEN",
        default=None,
        type="str",
        help="timeout between server requests (default `{}`)".format(
            default_config["API_TOKEN"]
        )
    )
    oprs.add_option(
        "-V",
        "--verify-certificate",
        dest="VERIFY_SSL",
        default=None,
        type="int",
        help="key to verify certificate (default `{}`)".format(
            default_config["VERIFY_SSL"]
        )
    )
    oprs.add_option(
        "--ssh-key",
        dest="SSH_KEY",
        default=None,
        type="str",
        help="path to ssh key (default `{}`)".format(default_config["SSH_KEY"])
    )
    oprs.add_option(
        "--save-job",
        dest="JOB_SAVE",
        default=None,
        action="store_true",
        help="leave job on local directory (default `{}`)".format(
            default_config["JOB_SAVE"]
        )
    )
    oprs.add_option(
        "-X",
        "--dry-run",
        dest="dryrun",
        default=False,
        action="store_true",
        help="Dry run for debugging"
    )
    oprs.add_option(
        "--generate-default-config",
        dest="dumpconf",
        default=False,
        action="store_true",
        help=""
    )
    oprs.add_option(
        "--logging-level",
        dest="logging_level",
        default="INFO",
        type="str",
        help="Set's logging level for worker only. ['DEBUG','INFO', 'WARNING', 'ERROR', 'CRITICAL'] (default INFO)"
    )


    opts, args = oprs.parse_args()
    if not opts.logging_level in "DEBUG INFO WARNING ERROR CRITICAL".split():
        opts.logging_level = "INFO"
    if opts.config_path is None:
        config = default_config
    else:
        try:
            with open(opts.config_path) as fd:
                config = json.load(fd)
        except BaseException as e:
            sys.stderr.write(f"[Worker] Cannot load `{opts.config_path}` : {e}\n")
            return 1
        for v in default_config:
            if not v in config:
                config[v] = default_config[v]
    opts = vars(opts)
    for v in default_config:
        if v == "dumpconf":
            continue
        elif not opts[v] is None:
            config[v] = opts[v]

    config = validate_config(config)
    if type(config) is str:
        sys.stderr.write(
            f"[Worker] configuration did not pass validation: `{config}` \n"
        )
        return 1

    if opts["dumpconf"]:
        if len(args) != 1:
            sys.stderr.write(f"[Worker] Cannot save config without path to file\n")
            return 1
        try:
            with open(args[0], "w") as fd:
                json.dump(config, fd, indent=4)
            sys.stderr.write(f'[Worker] Saved config into file "{args[0]}"\n')
            return 0
        except BaseException as e:
            sys.stderr.write(f'[Worker] Cannot save config into "{args[0]}" : {e}\n')
            return 1
    return main(config)


if __name__ == "__main__":
    sys.argv[0] = re.sub(r"(-script\.pyw|\.exe)?$", "", sys.argv[0])
    sys.exit(laucher())
