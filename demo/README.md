## Demo Web App

This demo application showcases agents talking to other agents over A2A.

![image](./a2a_demo_arch.png)

### JAAP deployment (this fork)

The demo runs next to the JAAP Maintenance RAG app on the JAAP server (192.168.3.56). Production users keep using the existing app on `:9000`. This UI runs on `:9001` for A2A R&D: the Host Agent forwards maintenance questions over A2A to the [JAAP KM agent](/samples/python/agents/jtron_km/README.md) on `127.0.0.1:9002`. That agent queries the same backend and DGX Spark knowledge base. The Host Agent's LLM is the local vLLM (Qwen3-VL) on the DGX, reached through LiteLLM. No Google API is used.

![JAAP deployment](./a2a_jaap_arch.png)

Regenerate the diagram with `python3 demo/draw_jaap_arch.py`.

Fork-specific UI settings in `demo/ui/.env`:

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL` | Host Agent LLM via LiteLLM (DGX vLLM). When set, the Google API key dialog is skipped. |
| `A2A_UI_PORT` | UI port (`9001`, on the LAN router allow-list). |
| `A2A_REMOTE_AGENTS` | Comma-separated agent URLs registered automatically at startup (`http://127.0.0.1:9002`). |
| `JTRON_BACKEND_URL` | Backend used for sign-in (default `https://127.0.0.1:9000`). Users sign in with their existing accounts. |
| `JTRON_AUTH_DISABLED` | `1` turns off the sign-in gate. Development only. |
| `A2A_UI_PUBLIC_URL` | Base URL for the Sign-out link (default `http://192.168.3.56:<A2A_UI_PORT>`). |

To run the UI as a service, use `bash demo/ui/scripts/install-systemd.sh` (installs `a2a-host-ui.service`).

### Earlier test setup

The original test of this fork used the LangGraph currency agent as the remote agent:

![earlier test setup](./a2a_demo_arch_current.png)

- The frontend is a [mesop](https://github.com/mesop-dev/mesop) web application that renders conversations as content between the end user and the "Host Agent". This app can render text content, thought bubbles, web forms (requests for input from agents), and images. More content types coming soon

- The [Host Agent](/samples/python/hosts/multiagent/host_agent.py) is a Google ADK agent which orchestrates user requests to Remote Agents.

- Each [Remote Agent](/samples/python/hosts/multiagent/remote_agent_connection.py) is an A2AClient running inside a Google ADK agent. Each remote agent will retrieve the A2AServer's [AgentCard](https://google.github.io/A2A/#documentation?id=agent-card) and then proxy all requests using A2A.

## Features

<need quick gif>

### Dynamically add agents

Clicking on the robot icon in the web app lets you add new agents. Enter the address of the remote agent's AgentCard and the app will fetch the card and add the remote agent to the local set of known agents.

### Speak with one or more agents

Click on the chat button to start or continue an existing conversation. This conversation will go to the Host Agent which will then delegate the request to one or more remote agents.

If the agent returns complex content - like an image or a web-form - the frontend will render this in the conversation view. The Remote Agent will take care of converting this content between A2A and the web apps native application representation.

### Explore A2A Tasks

Click on the history to see the messages sent between the web app and all of the agents (Host agent and Remote agents).

Click on the task list to see all the A2A task updates from the remote agents

## Prerequisites

- Python 3.12 or higher
- UV
- Agent servers speaking A2A ([use these samples](/samples/python/agents/README.md))
- Authentication credentials (API Key or Vertex AI)

## Running the Examples

1. Navigate to the demo ui directory:
   ```bash
   cd demo/ui
   ```
2. Create an environment file with your API key or enter it directly in the UI when prompted:

   **Option A: Google AI Studio API Key**

   ```bash
   echo "GOOGLE_API_KEY=your_api_key_here" >> .env
   ```

   Or enter it directly in the UI when prompted.

   **Option B: Google Cloud Vertex AI**

   ```bash
   echo "GOOGLE_GENAI_USE_VERTEXAI=TRUE" >> .env
   echo "GOOGLE_CLOUD_PROJECT=your_project_id" >> .env
   echo "GOOGLE_CLOUD_LOCATION=your_location" >> .env
   ```

   Note: Ensure you've authenticated with gcloud using `gcloud auth login` first.

   For detailed instructions on authentication setup, see the [ADK documentation](https://google.github.io/adk-docs/get-started/quickstart/#set-up-the-model).

3. Run the front end example:

   ```bash
   uv run main.py
   ```

   Note: The application runs on port 12000 by default

4. Interact with the demo, and add some sample agents which speak A2A:

   You can ask the demo agent _"What remote agents do you have access to?"_
   and there should not be any.

   Next go start up **any** sample agent:

   ```bash
   cd ../../samples/python/agents/google_adk/
   cp ../../../../demo/ui/.env ./
   uv run .
   ```

   Back in the demo UI you can go to the _Remote Agents_ tab and add this agent's address:

   ```
   localhost:10002
   ```

   Then you can converse with the demo agent and it should now have access to the _Reimbursement Agent_.

   You can ask it to _"reimburse lunch for 20 EUR but needs to be converted to USD ahead of time."_

   Answer it's questions in a normal... If you need help converting currency, try adding the LangGraph sample agent too.

   Review the events to see what happened.

## Build Container Image

Agent can also be built using a container file.

1. Navigate to the `samples/python` directory:

  ```bash
  cd samples/python
  ```

2. Build the container file

    ```bash
    podman build -f demo/ui/Containerfile . -t a2a-ui
    ```

> [!Tip]  
> Podman is a drop-in replacement for `docker` which can also be used in these commands.

3. Run you container

    ```bash
    podman run -p 12000:12000 --network host a2a-ui
    ```

> [!Important]  
> Using the `host` network not recommended in production.
