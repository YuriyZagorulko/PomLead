FROM node:22-slim

# Claude Code CLI (npm installs the native binary; it does not run on Node at runtime).
ARG CLAUDE_CODE_VERSION=latest
RUN npm install -g @anthropic-ai/claude-code@${CLAUDE_CODE_VERSION} \
    && npm cache clean --force

WORKDIR /app
COPY server.mjs args.mjs ./

ENV PORT=8098 \
    DISABLE_AUTOUPDATER=1 \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
EXPOSE 8098

USER node
CMD ["node", "server.mjs"]
