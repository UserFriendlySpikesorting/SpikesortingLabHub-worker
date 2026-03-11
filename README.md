# The worker for Spikesorting LabHub
This is a simple worker demon, which fetches sorting jobs from [SpikesortingLabHub server](https://github.com/UserFriendlySpikesorting/SpikesortingLabHub-server)
and executes the sorting job locally.

The worker's functionality matches the user-friendly command line interface [runthepipe](https://github.com/UserFriendlySpikesorting/SpikesortingLabHub-CLI).

## Installation
```bash
pip install git+https://github.com/UserFriendlySpikesorting/SpikesortingLabHub-worker.git
```

## Server - worker protocol
The worker fetches jobs and reports progress through Rest API. Therefore, the worker initiates every new communication.
The worker should also have `WR` access to the data on the TrueNAS so it can read data for sorting jobs and upload sorting results back to the data storage.

## Worker configuration
The worker must have the configuration file with all parameters required for worker functionality. By default, it will try to read `SSLH_worker.json` in the running directory. However, the name of the configuration file can be altered by `-C` or `--configuration-file` CLI options.
The configuration file has a `JSON` format and consists of a dictionary as the root object.
The required and optional entries in the dictionary are given below.

| Entry      | Type      | Meaning                                            |
|:----------:|:---------:|:---------------------------------------------------|
|`SERVER`    | IP or URL | SsLH Server IP or URL                              |
|`SSH_KEY`   | string    | Name of SSH key used for SSHFS mounting            |
|`NAS`       | string    | local path on which NAS should be mounted. Paths in job configuration can use `$NAS$` pattern which will be replaced by this entry|
|`LOCAL`     | string    | path for local storage used for spike sorting. If empty, the current directory is used. Paths in job configuration can use `$LOCAL$` pattern which will be replaced by this entry|
|`TIMEOUT`   | int       | time in seconds between job requests               |
|`API_TOKEN` | string    | Authentication token for accessing the REST API    |
|`VERIFY_SSL`| string    | Path to the SSL certificate or false to skip verification | 
|`JOB_SAVE`  | bool      | Whether to save fetched job JSON locally (defaults to true) |



## Running the Worker
Activate your Python environment and simply run:
```bash
$ python sslh-worker.py --help
Usage: sslh-worker.py [options] running_task.json

Options:
  -h, --help            show this help message and exit
  -c CONFIG_PATH, --configuration-file=CONFIG_PATH
                        sets a path to the worker configuration (default None)
  -u SERVER, --server-url=SERVER
                        server URL (default `localhost:8443/job_queue`)
  --ssh-key=SSH_KEY     path to ssh key (default ``)
  --NAS=NAS             path to NAS (default `/local/sslh-worker/fake-nas`)
  --local=LOCAL         path to local working directory (default `/local/sslh-
                        worker/testworkspace`)
  -T TIMEOUT, --timeout=TIMEOUT
                        timeout between server requests (default `10`)
  -A API_TOKEN, --API-token=API_TOKEN
                        timeout between server requests (default ``)
  -V VERIFY_SSL, --verify-certificate=VERIFY_SSL
                        key to verify certificate (default `False`)
  --save-job            leave job on local directory (default `False`)
  -X, --dry-run         Dry run for debugging
```

To run the service
```
python sslh-worker.py
```
Or with a custom config file
```
python sslh-worker --configuration-file path/to/your_config.json
```

To run the service in dry-run mode for debuging
```
python sslh-worker -X
```


## Future Additions
- create systemd unit
- support for SSHFS mounting via SSH_KEY and NAS

