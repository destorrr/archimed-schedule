(function () {
    var list = document.getElementById("row-order-list");
    var input = document.getElementById("row-order");
    if (!list || !input) return;
    var reset = document.getElementById("row-order-reset");
    if (reset) reset.addEventListener("click", function () {
        input.value = "";
        var legacy = document.querySelector('input[name="order"]');
        if (legacy) legacy.value = "";
    });
    list.addEventListener("click", function (event) {
        var direction = event.target.getAttribute("data-move");
        if (!direction) return;
        var item = event.target.parentNode;
        if (direction === "up" && item.previousElementSibling) {
            list.insertBefore(item, item.previousElementSibling);
        } else if (direction === "down" && item.nextElementSibling) {
            list.insertBefore(item.nextElementSibling, item);
        } else return;
        var pairs = [];
        for (var i = 0; i < list.children.length; i++) {
            pairs.push(list.children[i].getAttribute("data-pair"));
        }
        var visible = {};
        for (var k = 0; k < pairs.length; k++) visible[pairs[k]] = true;
        var saved = input.value ? input.value.split(",") : [];
        var result = [], next = 0;
        for (var n = 0; n < saved.length; n++) {
            result.push(visible[saved[n]] ? pairs[next++] : saved[n]);
        }
        while (next < pairs.length) result.push(pairs[next++]);
        input.value = result.join(",");
    });
})();
