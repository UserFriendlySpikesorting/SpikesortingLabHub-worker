from setuptools import setup

with open("requirements.txt", "r", encoding="utf-8") as fh:
    requirements = [line.strip() for line in fh if line.strip() and not line.startswith("#")]

setup(
    name="sslh-worker",
    # packages=['sslh-worker'],
    # package_dir={'sslh-worker': 'sslh-worker'},
    py_modules=['sslh-worker'],
    version="0.4.0",
    author="rth",
    author_email="rath@gwu.edu",
    description="A workhouse (the very backend) for distributed spikesorting LabHub",
    url="https://github.com/UserFriendlySpikesorting/SpikesortingLabHub-worker",
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: GPL 3",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.13",
    install_requires=requirements,
    scripts=["sslh-worker"]
)
