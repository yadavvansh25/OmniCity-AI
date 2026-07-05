FROM nginx:alpine
COPY frontend/ /usr/share/nginx/html/
# Provide a basic nginx.conf to handle port routing and routing fallback
RUN echo 'server { \
    listen ${PORT}; \
    location / { \
        root /usr/share/nginx/html; \
        index index.html index.htm; \
        try_files $uri $uri/ /index.html; \
    } \
}' > /etc/nginx/conf.d/default.conf.template

# Create a startup script to substitute the PORT var
RUN echo '#!/bin/sh' > /startup.sh && \
    echo 'envsubst "\${PORT}" < /etc/nginx/conf.d/default.conf.template > /etc/nginx/conf.d/default.conf' >> /startup.sh && \
    echo 'exec nginx -g "daemon off;"' >> /startup.sh && \
    chmod +x /startup.sh

ENV PORT=8080
EXPOSE 8080
CMD ["/startup.sh"]
