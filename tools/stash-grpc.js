((finish) => {
    if (typeof $argument === 'string' && JSON.parse($argument).enabled === false) {
        return finish({});
    }

    // Stash may expose gRPC response headers without HTTP/2 trailers.
    function $done(result) {
        if (result?.abort === true) return finish();
        const output = result?.response ?? result;
        const original = typeof $response === 'undefined' ? undefined : $response;
        if (output?.body instanceof Uint8Array && $request.headers.te === 'trailers'
            && !original?.trailers && !output.trailers && (output.status ?? original?.status ?? 200) === 200) {
            const headers = { ...original?.headers, ...output.headers };
            if (!Object.keys(headers).some(key => key.toLowerCase() === 'grpc-status')) {
                output.headers = { ...headers, 'grpc-status': '0' };
            }
        }
        return finish(...arguments);
    }

    /* upstream */
})($done);
