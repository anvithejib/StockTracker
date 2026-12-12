SwaggerUIBundle({
  url: "/openapi.json",
  dom_id: "#swagger",
  validatorUrl: null,
  presets: [SwaggerUIBundle.presets.apis],
  requestInterceptor: async (req) => {
    if (["POST", "PATCH", "DELETE"].includes(req.method?.toUpperCase())) {
      const csrf = (await (await fetch("/api/v1/auth/csrf")).json()).data
        .csrfToken;
      req.headers["X-CSRF-Token"] = csrf;
    }
    return req;
  },
});
