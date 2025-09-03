import json, time, os, sys, requests, logging
import importlib
import urllib3
#importing sslh-cli
import importlib  
sslh_cli = importlib.import_module("sslh-cli")

# Suppress SSL warnings for self-signed certificates
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Changing schema for a worker
# 1. it mast have job_id
if '>job_id' in runthepipe.JOB_CONFIG:
    del runthepipe.JOB_CONFIG['>job_id']
runthepipe.JOB_CONFIG['*job_id'] = str
# 2. it mast have SI version to ensure server and worker have the same version of SI
if '>si' in runthepipe.JOB_CONFIG:
    del runthepipe.JOB_CONFIG['>si']
runthepipe.JOB_CONFIG['*si'] = str
# 3. it mast set log level
if '>log_level' in runthepipe.JOB_CONFIG["*job_evn"]:
    del runthepipe.JOB_CONFIG["*job_evn"]['>log_level']
runthepipe.JOB_CONFIG["*job_evn"]['*log_level'] = str
# 4. it mast redirect logs to the NAS
if ">REDIRECT" in runthepipe.JOB_CONFIG["*job_evn"]:
    del runthepipe.JOB_CONFIG["*job_evn"][">REDIRECT"]
runthepipe.JOB_CONFIG["*job_evn"]["*REDIRECT"] = {
    '*log' : str,
    '*out' : str,
    '*err' : str
}

# Load configuration from JSON file
def load_config(path:str)->(dict,str):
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
def setup_logging(logfile:str,loglevel:str)->(int,str):
    try:
        os.makedirs(
            os.path.dirname(logfile), 
            exist_ok=True
        )
    except BaseException as e:
        return f'Cannot create directory logging directory: {e}'
    try:
        logging.basicConfig(
            filename = logfile,
            level    = eval(f'logging.{loglevel}'),
            format   = '%(asctime)s:%(name)-33s:%(lineno)-6d%(levelname)-8s:%(message)s'
        )
    except BaseException as e:
        return f'Cannot setup logging: {e}'
    return 0

def setup_std(outfile,errfile)->(int,str):
    if not outfile is None:
        try:
            os.makedirs(
                os.path.dirname(outfile), 
                exist_ok=True
            )
        except BaseException as e:
            return f'Cannot create directory for stdout file: {e}'
        sys.stdout = open(outfile,'a')
    if not errfile is None:
        try:
            os.makedirs(
                os.path.dirname(errfile), 
                exist_ok=True
            )
        except BaseException as e:
            return f'Cannot create directory for stderr file: {e}'
        sys.stderr = open(errfile,'a')
    return 0

# Utility to create a working directory for a job and save configuration in it
def create_base_directory_and_save_pipeline_json(job_config:dict)->(int,str):
    basedir = job_config['job_evn']['base directory'].replace('$LOCAL$',config["LOCAL"]).replace('$NAS$',config["NAS"])
    job_id  = job_config['job_id']
    try:
        os.makedirs(basedir, exist_ok=True)
    except BaseException as e:
        logging.error(f'Cannot create the base directory: {e}')
        return f'Cannot create the base directory: {e}'
    jobfilename = os.path.join(basedir, f"sslh-{job_id}.json")
    try:
        with open(jobfilename, "w") as fd:
            json.dump(job_config, fd, indent=4)
    except BaseException as e:
        logging.error(f'Cannot save job configuration into the file `{jobfilename}`: {e}')
        return f'Cannot save job configuration into the file `{jobfilename}`: {e}'
    return 0
        

# REST status update call to mark job status 'completed' or 'failed'
def mark_status(job_id:str, step_id:(str,None), status:str, api_url:str="", headers:dict={}, verify:str="", timeout:int=10):
    requests.post(
        f"{api_url}/status/",  # Endpoint from urls.py
        headers=headers,
        json={"job_id":job_id, "step_id": step_id, "status": status},
        verify=verify,
        timeout=timeout
    )

# Replace $LOCAL$ and $NAS$ in the entire job configuration
def resolve_paths(config:(dict,list,tuple), local:str, nas:str)->(dict,list,tuple):
    if type(config) is dict:
        for n in config:
            if type(config[n]) in (dict,list,tuple):
                config[n] = resolve_paths(config[n],local,nas)
            elif type(config[n]) is str:
                config[n] = config[n].replace('$LOCAL$',local).replace('$NAS$',nas)
        return config
    else:
        return [
            resolve_paths(x,local,nas) if type(x) in (dict,list,tuple) else \
            (
                x.replace('$LOCAL$',local).replace('$NAS$',nas) \
                if type(x) is str else \
                x
            )
            for x in config
        ]
                
# Dynamically load a function from runthepipe
def get_a_function(name:str):
    try:        
        fn = getattr(runthepipe, name)
    except AttributeError:
        raise ValueError(f"[Worker] Step `{step_name}` not found in `{STEP_MODULE}`")
    return fn


def run_the_job(config:dict, job_conf, api:(dict,None)):
    x = runthepipe.base_check(job_conf)
    if x != 0 :
        return f'Base Configuration Checkout fails :{x}'
    # Resolve all paths at ones
    job_conf = resolve_paths(job_conf, config["LOCAL"], config["NAS"])
    
    # setting log
    loglevel = job_conf['job_evn'].get('log_level', 'INFO')
    logfile  = job_conf['job_evn']['REDIRECT']['log']\
        if 'REDIRECT' in job_conf['job_evn'] and 'log' in job_conf['job_evn']['REDIRECT'] else \
        job_conf['job_evn']['base directory']+'/'+job_conf['job_id']+'.log'
    x = setup_logging(logfile,loglevel)
    if x != 0:
        return f'Cannot set up log file: {x}'
    # setting stdout and stderr
    x = setup_std(
        job_conf['job_evn']['REDIRECT']['out'] if 'REDIRECT' in job_conf['job_evn'] and 'out' in job_conf['job_evn']['REDIRECT'] else None, 
        job_conf['job_evn']['REDIRECT']['err'] if 'REDIRECT' in job_conf['job_evn'] and 'err' in job_conf['job_evn']['REDIRECT'] else None
        )
    if x != 0:
        return f'Cannot set up stdout/stderr files: {x}'
    
    x = runthepipe.job_sanity_check(job_conf)
    logging.debug(f"--->JOB Sanity: {x}")
    if x != 0:
        logging.error(f'Config did not pass sanity check: {x}')
        return f'Config did not pass sanity check:\n   {x}'
    # creating the base directory
    x = create_base_directory_and_save_pipeline_json(job_conf)
    if x != 0:
        logging.error(f'Cannot create or save job JSON: {x}')
        return f'Cannot create or save job JSON:\n   {x}'

    # Main job loop
    job_id = job_conf['job_id']
    logging.info(f"Job {job_id} runs")
    if not api is None: mark_status(job_id, None, "running", **api)
    carrier = {}
    for step in job_conf['job_steps']:
        function     = step[ 'function' ]
        identifier   = step['identifier']
        depends      = step[ 'depends'  ]

        #>> This part not needed any more because we resolved all string before.
        #   however, let's keep it here, just in case ;)
        # for n in 'input files,combined file,binfile,folder,probe,image,phy_folder,filename,destination'.split(','):
            # if not n in job_conf[identifier]:
                # continue
            # if type(job_conf[identifier][n]) is str:
                # job_conf[identifier][n] = job_conf[identifier][n].replace('$LOCAL$',config["LOCAL"]).replace('$NAS$',config["NAS"])
            # if type(job_conf[identifier][n]) is list and all([ type(up_path) is str for up_path in job_conf[identifier][n] ]) :
                # job_conf[identifier][n] = [
                    # up_path.replace('$LOCAL$',config["LOCAL"]).replace('$NAS$',config["NAS"])
                    # for up_path in job_conf[identifier][n]
                # ]
        #<<
        
        if not api is None: mark_status(job_id,identifier, "running", **api)
        logging.info(f" > Step: {function}:{identifier} runs")
        try:
            fn = get_a_function(function)
        except BaseException as e:
            logging.error(f'Cannot import `{function}` from `runthepipe` module')
            if not api is None: mark_status(job_id,identifier, "failed", **api)
            return f'Cannot import `{function}` from `runthepipe` module'
        try:
            carrier = fn(
                job_conf,
                identifier,
                depends,
                carrier )
        except BaseException as e:
            logging.error(f'Step function {function} #{identifier} returned an error: {e}')
            if not api is None: mark_status(job_id,identifier, "failed", **api)
            return f'Step function {function} #{identifier} returned an error: {e}'
        logging.info(f" > Step: {function}:{identifier} finished")
        if not api is None: mark_status(job_id,identifier, "completed", **api)
    logging.info(f"Job {job_id} Finished")
    if not api is None: mark_status(job_id, None, "completed", **api)
    return 0
    
# Worker loop
def main(config_path:str):
    
    config = load_config(config_path)
    if type(config) is str:
        sys.stderr.write(f"Worker Configuration is broken: {config}")
        exit( 1 )

    api_url = config["SERVER"]
    headers = {"Authorization": f"Token {config['API_TOKEN']}"}
    poll_interval = config.get("TIMEOUT", 10)
    timeout = config.get("TIMEOUT", 10)
    VERIFY_SSL = config.get("VERIFY_SSL", True)


    sys.stderr.write("[Worker] Starting REST-based polling loop")

    job_config = None  # Track currently running job

    try:
        while True:
            try:
                # Fetch the next job from the server
                res = requests.get(f"{api_url}/next-job/", headers=headers, verify=VERIFY_SSL, timeout=timeout)
                if res.status_code == 200:
                    default_stderr = sys.stderr
                    default_stdout = sys.stdout

                    job_config = res.json()
                    sys.stderr.write(f"\n[Worker] Fetched Job {job_config} from API\n")
                    x = run_the_job(config, job_config, { "api_url": api_url, "headers": headers,"verify" : VERIFY_SSL } )

                    sys.stderr = default_stderr
                    sys.stdout = default_stdout
                    logging.basicConfig(
                        level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s",
                        handlers=[logging.StreamHandler()]
                    )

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
                    time.sleep(5)

            except Exception as e:
                sys.stderr.write(f"[Worker] General error: {e}\n")
                time.sleep(5)

    except KeyboardInterrupt:
        sys.stderr.write("[Worker] Worker interrupted.\n")
        if job_config is not None:
            sys.stderr.write(f"[Worker] Current job {job_config} may be incomplete. Backend will handle recovery.\n")
        sys.stderr.write("[Worker] Exiting gracefully.\n")

if __name__ == "__main__":
    from optparse import OptionParser
    oprs = OptionParser("USAGE: %prog [options] running_task.json")
    oprs.add_option("-c", "--configuration-file",  dest="config_path", default="SSLH_worker.json", type="str",\
            help="sets a path to the worker configuration (default 'SSLH_worker.json')")
    opts, args = oprs.parse_args()

    # main(opts.config_path)

    #DB>>
    config = load_config(opts.config_path)
    with open(args[0]) as fd:
        job_conf = json.load(fd)
    print(
        run_the_job(config,job_conf,None)
    )
    #<<DB

