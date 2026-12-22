# ADR 0002: Ollama over Cloud LLM

## Context
Academic papers may contain sensitive, proprietary, or pre-publication research content. Sending paper text to a hosted LLM API can introduce data-transfer, cost, and latency considerations. A local inference option is desirable for deployments that want to keep LLM prompts within their own environment.

## Decision
The application uses Ollama through its configured URL; the default model is `llama3.1:8b`. In the supplied Compose setup, Ollama runs as a local service and performs inference there. The URL is configurable, so local inference is not guaranteed in every deployment.

Ollama addresses where LLM inference runs; it does not make all application communication local. The application also requests metadata from external OpenAlex and arXiv services, and the dashboard loads fonts from Google Fonts. Other configured services and model downloads may also involve network communication.

## Consequences
- In a self-hosted configuration, prompts sent to the local Ollama service need not be sent to a hosted LLM provider; operators remain responsible for validating their endpoint and network configuration.
- Local inference avoids per-request charges from a hosted LLM API, but still consumes local compute, memory, storage, and energy.
- Runtime and hardware requirements depend on the selected model, quantization, and deployment hardware; no fixed performance or memory benchmark is asserted.
