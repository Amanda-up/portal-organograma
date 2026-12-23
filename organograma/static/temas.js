(() => {
    "use strict";

    const STORAGE_KEY = "portal-organograma-tema";
    const body = document.body;
    const select = document.getElementById("theme-select");
    const temasValidos = new Set(["light", "dark", "auto"]);
    const preferenciaEscura = window.matchMedia("(prefers-color-scheme: dark)");

    function aplicarTema(tema) {
        const valor = temasValidos.has(tema) ? tema : "auto";
        body.dataset.theme = valor;
        if (select && select.value !== valor) select.value = valor;
    }

    let temaSalvo = "auto";
    try {
        const valor = window.localStorage.getItem(STORAGE_KEY);
        if (temasValidos.has(valor)) temaSalvo = valor;
    } catch (erro) {
        // Navegadores que bloqueiam armazenamento continuam usando o modo automático.
    }

    aplicarTema(temaSalvo);

    if (select) {
        select.addEventListener("change", () => {
            const novoTema = temasValidos.has(select.value) ? select.value : "auto";
            aplicarTema(novoTema);
            try {
                window.localStorage.setItem(STORAGE_KEY, novoTema);
            } catch (erro) {
                // A troca do tema continua funcional mesmo sem persistência local.
            }
        });
    }

    preferenciaEscura.addEventListener("change", () => {
        if (body.dataset.theme === "auto") aplicarTema("auto");
    });
})();
