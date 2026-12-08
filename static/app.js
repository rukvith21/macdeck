(function () {
  "use strict";

  var params = new URLSearchParams(window.location.search);
  var tokenFromUrl = params.get("token");
  if (tokenFromUrl) {
    localStorage.setItem("macdeck-token", tokenFromUrl);
    history.replaceState({}, "", "/");
  }
  var token = tokenFromUrl || localStorage.getItem("macdeck-token") || "";
  var actions = [];
  var deck = document.getElementById("deck");
  var status = document.getElementById("status");
  var message = document.getElementById("message");
  var command = document.getElementById("command");

  function showMessage(text, isError) {
    message.textContent = text;
    message.className = "message " + (isError ? "error" : "success");
  }

  function runAction(action) {
    showMessage("Running " + action.label + "…", false);
    return fetch("/api/action/" + encodeURIComponent(action.id), {
      method: "POST",
      headers: { "X-MacDeck-Token": token }
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) throw new Error(data.error || "Action failed");
        showMessage("Opened " + action.label + " on your Mac", false);
        if (navigator.vibrate) navigator.vibrate(35);
      });
    }).catch(function (error) {
      showMessage(error.message, true);
    });
  }

  function render() {
    deck.innerHTML = "";
    actions.forEach(function (action) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "tile";
      button.innerHTML = '<span class="icon"></span><span class="label"></span>';
      button.querySelector(".icon").textContent = action.icon || "◆";
      button.querySelector(".label").textContent = action.label;
      button.addEventListener("click", function () { runAction(action); });
      deck.appendChild(button);
    });
  }

  document.getElementById("command-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var query = command.value.trim().toLowerCase();
    var action = actions.find(function (item) {
      return item.id.toLowerCase() === query || item.label.toLowerCase() === query;
    });
    if (!action) {
      showMessage('No action named "' + command.value.trim() + '"', true);
      return;
    }
    command.value = "";
    command.blur();
    runAction(action);
  });

  if (!token) {
    status.textContent = "Not paired";
    showMessage("Open the complete pairing link shown on your Mac.", true);
    return;
  }

  fetch("/api/config", { headers: { "X-MacDeck-Token": token } })
    .then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) throw new Error(data.error || "Could not connect");
        document.getElementById("title").textContent = data.title;
        document.title = data.title;
        actions = data.actions;
        status.textContent = "Connected";
        status.classList.add("online");
        render();
      });
    })
    .catch(function (error) {
      status.textContent = "Offline";
      showMessage(error.message + ". Check that both devices use the same Wi-Fi.", true);
    });
}());
