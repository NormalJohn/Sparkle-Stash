const stashClient = $httpClient;
$httpClient = Object.create(stashClient);
$httpClient.get = (request, callback) => {
    if (!request.policy) return stashClient.get(request, callback);
    const { policy, headers, ...options } = request;
    return stashClient.get({
        ...options,
        headers: { ...headers, 'X-Stash-Selected-Proxy': encodeURIComponent(policy) },
    }, callback);
};
$httpClient.post = (request, callback) => stashClient.post(request, (error, response, body) => {
    if (response && response.trailers) {
        response = {...response, headers: {...response.headers, ...response.trailers}};
        delete response.trailers;
    }
    callback(error, response, body);
});
