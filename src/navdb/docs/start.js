// Calls that change data need the server's token, and an upload needs its file listed. Both are added here, so Execute just works.
SwaggerUIBundle({
  url: '/openapi.json', dom_id: '#docs', deepLinking: true, displayRequestDuration: true, defaultModelsExpandDepth: -1, docExpansion: 'list', validatorUrl: null,
  requestInterceptor: async request => {
    if (['GET', 'HEAD'].includes((request.method || 'GET').toUpperCase())) return request
    request.headers['X-Navdb-Token'] = (await (await fetch('/api/security-token')).json()).csrf_token
    if (request.body instanceof File) request.headers['X-Files'] = encodeURIComponent(JSON.stringify([[request.body.name, request.body.size]]))
    else request.headers['Content-Type'] = 'application/json'
    return request
  },
})
