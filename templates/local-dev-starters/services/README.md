# Local mock API starter

Use this starter to test a client before its real service is ready. It has no credentials, databases, or project files. The standard-library Python server has no packages to install. It is a test fixture, not a production server.

1. Start Docker Desktop with Linux containers. This template requires Docker Engine 28 or later for the loopback publishing behavior and a Compose release with the up --wait option.
2. To prepare a new machine, download the pinned image once:

   ~~~powershell
   docker pull docker.io/library/python@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e
   ~~~

3. In this folder, run:

   ~~~powershell
   & .\Test-Compose.ps1
   ~~~

The test uses a new Compose project and a host-assigned port on 127.0.0.1. It waits for the container, checks the four responses, then removes only its project. The image stays cached. The test does not pull an image or build anything. It does not test host firewall rules, Internet isolation, or database behavior.

| Request | Expected result |
| --- | --- |
| GET /health | 200, ready |
| GET /v1/items | 200, one synthetic item |
| GET /v1/failure | 503, controlled service error |
| GET /not-a-route | 404, unknown path |

For manual testing, choose a new project name, use docker compose -p YOUR_NAME up -d --wait, and find its address with docker compose -p YOUR_NAME port mock 8080. After the test, use docker compose -p YOUR_NAME down.

Source for loopback port behavior: https://docs.docker.com/engine/network/port-publishing/
