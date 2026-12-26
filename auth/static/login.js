const password = document.querySelector("#password");
document.querySelector("#show").addEventListener("click", function () {
    const show = password.type === "password";
    password.type = show ? "text" : "password";
    this.textContent = show ? "Hide" : "Show";
    this.setAttribute("aria-pressed", show);
});
