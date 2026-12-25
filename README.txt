
= Develop and Use =

  ollama pull qwen3-coder:30b
  ollama run qwen3-coder:30b

  llama-server \
    -m ~/lib/models/qwen3.5/Qwen3.5-4B-Q4_K_M.gguf \
    -ngl 99 \
    -c 8192 \
    --host 127.0.0.1 \
    --port 8080

  llama-server \
    -m ~/lib/models/qwen3.5/Qwen3.5-4B-Q4_K_M.gguf \
    -ngl 99 \
    -c 8192 \
    --host 0.0.0.0 \
    --port 8080 \
    --reasoning off \
    --n-predict -1


  == Use pi ==

    From: https://pi.dev/docs/latest/containerization

      docker build -t sandboxed_pi -f Dockerfile.pi . -t piousbox/sandboxed_pi:0.4.0
      # docker push piousbox/sandboxed_pi:0.4.0

      docker run --rm -it \
        -v "$PWD:/workspace" \
        -v "/Users/piousbox/projects/docker_harness/volumes/pi-agent:/root/.pi/agent" \
        piousbox/sandboxed_pi:0.4.0

    === run a browser with pi.dev ===

      alias brave='/Applications/Brave\ Browser.app/Contents/MacOS/Brave\ Browser'
      brave --remote-debugging-port=9222 --user-data-dir="$HOME/.brave-debug"

      pi mcp add chrome-devtools -- npx -y chrome-devtools-mcp@latest \
        --no-usage-statistics --browserUrl=http://localhost:9222

    docker run --rm -it   -v pi-agent-home:/data   alpine sh -c "cd /data ; find ." /data
    docker run --rm -it   -v pi-agent-home:/data   alpine:3.25.0 sh -c "cd /data ; find ." /data



  == Use cursor ==

    docker build -f Dockerfile.cursor -t piousbox/cursor-sandbox:0.1.0 .
    docker push piousbox/cursor-sandbox:0.1.0

    docker run --rm -it \
      -e CURSOR_API_KEY="$CURSOR_API_KEY" \
      -v "$PWD:/workspace" \
      -v "cursor-config:/root/.cursor" \
      -w /workspace \
      cursor-sandbox

