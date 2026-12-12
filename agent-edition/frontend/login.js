const form = document.querySelector("#login-form");
const message = document.querySelector("#login-message");
const next = new URLSearchParams(location.search).get("next");
const redirect = next?.startsWith("/training.html?") ? next : "/games.html";
let registering = false;
document.querySelector("#login-switch").onclick = () => {
  registering = !registering;
  document.querySelector("#login-title").textContent = registering ? "建立訓練帳號" : "訓練登入";
  document.querySelector("#login-submit").textContent = registering ? "註冊" : "登入";
  document.querySelector("#login-switch").textContent = registering ? "已有帳號，返回登入" : "建立新帳號";
  document.querySelector("#confirm-field").hidden = !registering;
  form.elements.confirm.disabled = !registering;
  form.elements.confirm.required = registering;
  form.elements.password.autocomplete = registering ? "new-password" : "current-password";
  form.elements.account.placeholder = registering ? "自訂帳號，可使用中文" : "輸入註冊時的名稱或帳號代碼";
  form.elements.password.value = form.elements.confirm.value = "";
  document.querySelector(".intro p").textContent = registering ? "建立後會自動登入，請記住你的帳號和密碼。" : "使用自己的帳號登入，訓練紀錄會自動儲存。";
  form.elements.account.focus();
  message.textContent = "";
};
form.onsubmit = async event => {
  event.preventDefault();
  const fields = new FormData(form);
  if (registering && fields.get("password") !== fields.get("confirm")) {
    message.textContent = "兩次輸入的密碼不一致。";
    return;
  }
  const endpoint = registering ? "/api/login/name/register" : "/api/login/name";
  const buttons = [...form.querySelectorAll("button")];
  buttons.forEach(button => button.disabled = true);
  try {
    const response = await fetch(endpoint, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({name: fields.get("account"), password: fields.get("password")}),
    });
    if (!response.ok) {
      const {detail} = await response.json();
      message.textContent = typeof detail === "string" ? detail : "請確認帳號與密碼長度。";
      return;
    }
    location.assign(redirect);
  } catch {
    message.textContent = "目前無法連線，請稍後再試。";
  } finally {
    buttons.forEach(button => button.disabled = false);
  }
};
