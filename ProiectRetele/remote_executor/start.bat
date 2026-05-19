@echo off
cd /d "%~dp0"

echo [*] Building and starting Docker containers...
docker-compose up --build -d

echo [*] Opening terminal windows...
start "Server Logs" cmd /k "docker logs -f retele_server"
start "Client1" cmd /k "docker attach --sig-proxy=false retele_client1"
start "Client2" cmd /k "docker attach --sig-proxy=false retele_client2"

echo [*] All windows launched. Clientii pornesc in 3 secunde.
