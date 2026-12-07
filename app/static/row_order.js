(function () {
    var list = document.getElementById("row-order-list");
    var input = document.getElementById("row-order");
    if (!list || !input) return;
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
        input.value = pairs.join(",");
    });
})();
