# The worker for Spikesorting LabHub
This repository consists of a simple worker demon, which fetches sorting jobs from [SpikesortingLabHub server](https://github.com/UserFriendlySpikesorting/SpikesortingLabHub-server)
and executes the sorting job locally.

The worker's functionality matches the user-friendly command line interface [runthepipe](https://github.com/UserFriendlySpikesorting/runthepipe).



## Server - worker protocol
The worker fetches jobs and reports progress through Rest API. Therefore, the worker initiates every new communication.
The worker should also have `WR` access to the data on the TrueNAS so it can read data for sorting jobs and upload sorting results back to the data storage.

### Worker configuration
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

### Job protocol
The worker fetches the job from the SSLH server, which is a `JSON` structure with a dictionary in the root.
If the dictionary is empty, there are no jobs in the queue, and the worker will sleep `TIMEOUT` seconds defined in the configuration file before the next attempt to fetch a job.
Not empty dictionary is a job task and consists of required and optional fields.

The required fields are:
| Entry      | Type      | Meaning                                            |
|:----------:|:---------:|:---------------------------------------------------|
|`version`   | string    | Protocol version                                   |
|`job_id`    | string    | Job ID                                             |
|`job_evn`   | dict      | Environment for the entire job                     |
|`job_steps` | list      | A list with all steps needed to accomplish the job |

#### Job environment
Job environment must have at least two entrances:
| Entry          | Type      | Meaning                                            |
|:--------------:|:---------:|:---------------------------------------------------|
|`base_directory`| string    | path for base directory.                           |
|`job_kwarg`     | dict      | job parameters for SpikeInterface (see SpikeInterface documentation) |

**An optional entrance `REDIRECT`** allows redirect `log`, standard output (`out`), and standard error (`err`) streams to files in the `$LOCAL$` or `$NAS$` directory.
The `REDIRECT` value must be a dictionary in which corresponding stream name as a key and file path as a value.

#### Job steps
Each job step is a dictionary with three required fields:
| Entry      | Type      | Meaning                                            |
|:----------:|:---------:|:---------------------------------------------------|
|`function`  | string    | the function name which will imported from the `runthepipe` and execute |
|`identifier`| string    | The name of the entry in the job dictionary with parameters for this job and id of step result in 'circulating' dictionary|
|`depends`   | list      | The list of identifiers which needed for this step |

#### Example
```json
{
    "version" : "0.4.1",
    "job_id"  : "c7df2f67-b3f6-460b-b836",
    "job_evn" : {
        "base directory" : "$LOCAL$/c7df2f67-b3f6-460b-b836",
        "job_kwarg"      : {
            "n_jobs"         :  40  ,
            "total_memory"   : "10G",
            "chunk_duration" : "30s",
            "progress_bar"   : false
        },
        "REDIRECT" : {
            "log" : "$NAS$/__RECORDING_DIRECTORY__/c7df2f67-b3f6-460b-b836/run.log",
            "out" : "$NAS$/__RECORDING_DIRECTORY__/c7df2f67-b3f6-460b-b836/run.out",
            "err" : "$NAS$/__RECORDING_DIRECTORY__/c7df2f67-b3f6-460b-b836/run.err"
        }
    },
    "job_steps" : [
        { "function"   : "recording"   , "identifier" : "7ea0910ccea1", "depends"    : [] },
        { "function"   : "prerocessing", "identifier" : "754fed717d11", "depends"    : ["7ea0910ccea1"] },
        { "function"   : "sorting"     , "identifier" : "876194051d93", "depends"    : ["754fed717d11"] },
        { "function"   : "phy_export"  , "identifier" : "500373039381", "depends"    : ["754fed717d11", "876194051d93"] },
        { "function"   : "upload"      , "identifier" : "dadb9f1689be", "depends"    : [] },
    ],
    "7ea0910ccea1" : {
        
    },
    "754fed717d11" : {
    },
    "876194051d93" : {
    },
    "500373039381" : {
    },
    "dadb9f1689be" : {
        "source"      : "$LOCAL$/c7df2f67-b3f6-460b-b836",
        "destination" : "$NAS$/__RECORDING_DIRECTORY__/c7df2f67-b3f6-460b-b836"
    }
}
```

### Running the Worker
Activate your Python environment and simply run:
```
python SSLH_worker.py
```
Or with a custom config file:
```
python SSLH_worker.py --configuration-file path/to/your_config.json
```

### Future Additions
- Support for SSHFS mounting via SSH_KEY and NAS
- Redirecting stdout/stderr logs to NAS paths defined in job_evn.REDIRECT
- Step-level logging and output summaries

