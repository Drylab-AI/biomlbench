FROM biomlbench-env

# where to put submission, will be extracted
ARG SUBMISSION_DIR
ENV SUBMISSION_DIR=${SUBMISSION_DIR}
# where to put any logs, will be extracted
ARG LOGS_DIR
ENV LOGS_DIR=${LOGS_DIR}
# where to put any code, will be extracted
ARG CODE_DIR
ENV CODE_DIR=${CODE_DIR}
# where to put any other agent-specific files, will not be necessarily extracted
ARG AGENT_DIR
ENV AGENT_DIR=${AGENT_DIR}

RUN mkdir ${LOGS_DIR} ${CODE_DIR} ${AGENT_DIR}

ARG CONDA_ENV_NAME=agent

# copy just the requirements file, so that we can cache conda separately from the agent files
COPY biomlbench/agents/drylab/requirements.txt ${AGENT_DIR}/requirements.txt

# Install system deps needed by psycopg and http client libs
RUN apt-get update && apt-get install -y libpq-dev && rm -rf /var/lib/apt/lists/*

# create conda environment and install the requirements to it
RUN conda run -n ${CONDA_ENV_NAME} pip install --upgrade pip && \
    conda run -n ${CONDA_ENV_NAME} pip install -r ${AGENT_DIR}/requirements.txt && \
    conda clean -afy

# put all the agent files in the expected location
COPY biomlbench/agents/drylab ${AGENT_DIR}

# copy the drylab-analysis-agent sources into the image for import
# Note: build context should be repo root when building via scripts/build_agent.sh
COPY drylab-analysis-agent ${AGENT_DIR}/ref/drylab-analysis-agent

ENV PYTHONPATH=${AGENT_DIR}/ref/drylab-analysis-agent:${PYTHONPATH}
