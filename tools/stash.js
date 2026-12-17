((finish) => {
    function $done(result) {
        if (result?.abort === true) return finish();
        return finish(...arguments);
    }

    /* upstream */
})($done);
