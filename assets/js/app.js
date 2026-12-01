/*
 * RachAi · comportamento das telas.
 *
 * Tudo aqui é melhoria progressiva: sem JavaScript os formulários continuam
 * enviando normalmente (só perdem o modal de confirmação, o card do Pix, o
 * copiar e as contas ao vivo da despesa).
 */
(function () {
  "use strict";

  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function $(sel, root) { return (root || document).querySelector(sel); }

  function openDialog(dialog) {
    if (!dialog) return;
    if (typeof dialog.showModal === "function") {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute("open", "");
    }
  }

  // ---------- comprovantes na lista de despesas ----------
  // As imagens vêm em data-src: só são baixadas quando alguém abre o diálogo.
  function openAttachments(dialog) {
    if (!dialog) return;
    dialog.querySelectorAll("img[data-src]").forEach(function (img) {
      if (!img.getAttribute("src")) img.src = img.dataset.src;
    });
    openDialog(dialog);
  }

  function stepGallery(button) {
    var dialog = button.closest("dialog");
    var gallery = dialog && dialog.querySelector(".attach-gallery");
    if (!gallery) return;
    var step = Number(button.dataset.attachStep) || 1;
    gallery.scrollBy({ left: step * gallery.clientWidth, behavior: reduceMotion ? "auto" : "smooth" });
  }

  // ---------- copiar ----------
  function copyFrom(button) {
    var input = document.getElementById(button.dataset.copyTarget);
    if (!input) return;
    var label = button.querySelector("[data-copy-label]") || button;
    var original = label.dataset.original || label.textContent;
    label.dataset.original = original;
    var done = function () {
      label.textContent = "Copiado!";
      clearTimeout(button._copyTimer);
      button._copyTimer = setTimeout(function () { label.textContent = original; }, 1800);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(input.value).then(done, function () { input.select(); });
    } else {
      input.focus();
      input.select();
      try { document.execCommand("copy"); done(); } catch (e) { /* o texto fica selecionado */ }
    }
  }

  // ---------- card do Pix ----------
  function openPerson(trigger) {
    var dialog = document.getElementById("person-dialog");
    if (!dialog) return;
    var d = trigger.dataset;
    var pix = d.personPix || "";
    $("[data-person-name]", dialog).textContent = d.personName || "";
    $("[data-person-none-name]", dialog).textContent = d.personName || "";
    var sub = $("[data-person-sub]", dialog);
    sub.textContent = d.personSub || "";
    sub.hidden = !d.personSub;
    var avatar = $("[data-person-avatar]", dialog);
    avatar.textContent = d.personIni || "";
    avatar.className = "avatar avatar-lg av-" + (d.personTone || "1");
    $("#person-dialog-key").value = pix;
    $("[data-person-key-text]", dialog).textContent = pix;
    $("[data-pix-has]", dialog).hidden = !pix;
    $("[data-pix-none]", dialog).hidden = !!pix;
    var copyLabel = $("[data-copy-label]", dialog);
    if (copyLabel && copyLabel.dataset.original) copyLabel.textContent = copyLabel.dataset.original;
    openDialog(dialog);
  }

  // ---------- confirmação (substitui o confirm() do navegador) ----------
  var pending = null;

  function askConfirm(source) {
    var dialog = document.getElementById("confirm-dialog");
    if (!dialog || typeof dialog.showModal !== "function") return false;
    var d = source.dataset;
    var tone = d.confirmTone || "primary";
    $("[data-confirm-title]", dialog).textContent = d.confirm || "Confirmar?";
    $("[data-confirm-body]", dialog).textContent = d.confirmBody || "";
    var ok = $("[data-confirm-ok]", dialog);
    ok.textContent = d.confirmOk || "Confirmar";
    ok.className = "btn " + (tone === "danger" ? "btn-danger" : "btn-primary");
    dialog.querySelectorAll("[data-confirm-icon]").forEach(function (el) {
      el.hidden = el.dataset.confirmIcon !== tone;
    });
    pending = source;
    openDialog(dialog);
    return true;
  }

  function runConfirmed() {
    var source = pending;
    pending = null;
    if (!source) return;
    if (source.tagName === "A") {
      window.location.href = source.href;
      return;
    }
    source.dataset.confirmed = "1";
    if (source.hasAttribute("data-celebrate") && !reduceMotion) {
      source.classList.add("settling");
      var coin = document.querySelector("[data-hero-coin]");
      if (coin && source.hasAttribute("data-mine")) coin.classList.add("joined");
      setTimeout(function () { source.submit(); }, 1000);
    } else {
      source.submit();
    }
  }

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!form.hasAttribute("data-confirm") || form.dataset.confirmed) return;
    if (askConfirm(form)) event.preventDefault();
  });

  document.addEventListener("click", function (event) {
    var t = event.target;
    var el;
    if ((el = t.closest("[data-copy-target]"))) { copyFrom(el); return; }
    if ((el = t.closest(".person-link"))) { openPerson(el); return; }
    if ((el = t.closest("[data-attach-open]"))) { openAttachments(document.getElementById(el.dataset.attachOpen)); return; }
    if ((el = t.closest("[data-attach-step]"))) { stepGallery(el); return; }
    if ((el = t.closest("[data-open-dialog]"))) { openDialog(document.getElementById(el.dataset.openDialog)); return; }
    if ((el = t.closest("[data-close-dialog]"))) { var dlg = el.closest("dialog"); if (dlg) dlg.close(); return; }
    if ((el = t.closest("[data-confirm-ok]"))) { var cd = el.closest("dialog"); if (cd) cd.close(); runConfirmed(); return; }
    if ((el = t.closest("a[data-confirm]"))) { if (askConfirm(el)) event.preventDefault(); return; }
    if ((el = t.closest("[data-toast-close]"))) { dismissToast(el.closest(".toast")); return; }
    if ((el = t.closest("[data-fill-target]"))) {
      var target = document.getElementById(el.dataset.fillTarget);
      if (target) { target.value = el.dataset.fillValue || el.textContent.trim(); target.focus(); }
    }
  });

  // clique no fundo escuro fecha o diálogo
  document.querySelectorAll("dialog").forEach(function (dialog) {
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) dialog.close();
    });
    dialog.addEventListener("close", function () {
      if (dialog.id === "confirm-dialog") pending = null;
    });
  });

  // ---------- toasts ----------
  function dismissToast(toast) {
    if (!toast || toast.classList.contains("is-leaving")) return;
    toast.classList.add("is-leaving");
    setTimeout(function () { toast.hidden = true; }, 260);
  }
  document.querySelectorAll(".toast").forEach(function (toast) {
    setTimeout(function () { dismissToast(toast); }, 5000);
  });

  // ---------- aparência (Minha conta) ----------
  var picker = document.querySelector("[data-theme-picker]");
  if (picker) {
    var current = "auto";
    try { current = localStorage.getItem("rachai-theme") || "auto"; } catch (e) { /* sem storage: fica no automático */ }
    picker.hidden = false;
    picker.querySelectorAll('input[name="theme-choice"]').forEach(function (radio) {
      radio.checked = radio.value === current;
      radio.addEventListener("change", function () {
        var value = radio.value;
        try {
          if (value === "auto") localStorage.removeItem("rachai-theme");
          else localStorage.setItem("rachai-theme", value);
        } catch (e) { /* ignora: vale só até recarregar */ }
        if (value === "auto") document.documentElement.removeAttribute("data-theme");
        else document.documentElement.setAttribute("data-theme", value);
      });
    });
  }

  // ---------- select que já envia o formulário (ex.: escolher a pessoa) ----------
  // Sem JS fica o botão do lado; com JS ele some e a troca do select basta.
  document.querySelectorAll("select[data-autosubmit]").forEach(function (select) {
    var button = select.form && select.form.querySelector("[data-autosubmit-btn]");
    if (button) button.hidden = true;
    select.addEventListener("change", function () { select.form.submit(); });
  });

  // ---------- formulário de despesa: contas ao vivo ----------
  var form = document.getElementById("expense-form");
  if (form) setupExpenseForm(form);
  if (form) setupAttachments(form);

  // ---------- formulário de despesa: comprovantes ----------
  // Reduz cada imagem no navegador (lado maior até 1600 px, JPEG) antes de enviar,
  // para caber no limite da hospedagem. Sem DataTransfer (navegador antigo) o
  // campo de arquivo funciona do jeito nativo e o servidor valida tudo.
  var ATTACH_MAX_SIDE = 1600;
  var ATTACH_QUALITY = 0.8;

  function compressImage(file) {
    return new Promise(function (resolve) {
      var url = URL.createObjectURL(file);
      var img = new Image();
      img.onload = function () {
        var scale = Math.min(1, ATTACH_MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
        var canvas = document.createElement("canvas");
        canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
        canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
        var ctx = canvas.getContext("2d");
        // PNG transparente vira fundo branco, não preto, no JPEG.
        ctx.fillStyle = "#fff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);
        canvas.toBlob(function (blob) {
          if (!blob || blob.size >= file.size) { resolve(file); return; }
          var name = file.name.replace(/\.[^.]+$/, "") + ".jpg";
          resolve(new File([blob], name, { type: "image/jpeg", lastModified: Date.now() }));
        }, "image/jpeg", ATTACH_QUALITY);
      };
      // Formato que o navegador não abre: segue o original e o servidor decide.
      img.onerror = function () { URL.revokeObjectURL(url); resolve(file); };
      img.src = url;
    });
  }

  function setupAttachments(form) {
    var field = form.querySelector("[data-attach]");
    var input = form.querySelector("#attachments");
    if (!field || !input) return;
    try { new DataTransfer(); } catch (e) { return; }

    var max = Number(field.dataset.attachMax) || 3;
    var totalMax = Number(field.dataset.attachTotalMax) || Infinity;
    var list = field.querySelector("[data-attach-list]");
    var pick = field.querySelector("[data-attach-pick]");
    var full = field.querySelector("[data-attach-full]");
    var note = field.querySelector("[data-attach-note]");
    var chosen = []; // { file, url, item }
    var busy = null; // compressão em andamento (Promise) ou null
    var submitQueued = false;

    function keptSaved() {
      return field.querySelectorAll('input[name="remove_attachments"]:not(:checked)').length;
    }

    function chosenBytes() {
      return chosen.reduce(function (sum, c) { return sum + c.file.size; }, 0);
    }

    function leftOut(n) {
      return n === 1 ? "1 imagem ficou de fora" : n + " imagens ficaram de fora";
    }

    function say(text) {
      note.textContent = text || "";
      note.hidden = !text;
    }

    function syncInput() {
      var dt = new DataTransfer();
      chosen.forEach(function (c) { dt.items.add(c.file); });
      input.files = dt.files;
    }

    function render() {
      var isFull = keptSaved() + chosen.length >= max;
      pick.hidden = isFull;
      full.hidden = !isFull;
      field.querySelectorAll("[data-attach-saved]").forEach(function (item) {
        item.classList.toggle("is-removed", item.querySelector("input").checked);
      });
    }

    function addThumb(entry) {
      var item = document.createElement("li");
      item.className = "attach-item is-new";
      var img = document.createElement("img");
      img.src = entry.url;
      img.alt = "Nova imagem";
      var remove = document.createElement("button");
      remove.type = "button";
      remove.className = "attach-x";
      remove.setAttribute("aria-label", "Tirar " + entry.file.name);
      var mark = document.createElement("span");
      mark.className = "attach-x-do";
      mark.setAttribute("aria-hidden", "true");
      mark.textContent = "×";
      remove.appendChild(mark);
      remove.addEventListener("click", function () {
        chosen = chosen.filter(function (c) { return c !== entry; });
        URL.revokeObjectURL(entry.url);
        item.remove();
        syncInput();
        say("");
        render();
        input.focus();
      });
      item.appendChild(img);
      item.appendChild(remove);
      list.appendChild(item);
      entry.item = item;
    }

    input.addEventListener("change", function () {
      var picked = Array.prototype.slice.call(input.files || []);
      var room = max - keptSaved() - chosen.length;
      // O input agora só tem as recém-escolhidas; devolve a lista completa já.
      syncInput();
      say("");
      if (!picked.length) { render(); return; }
      var left = Math.max(0, picked.length - Math.max(0, room));
      if (room <= 0) { say(leftOut(left) + ": o máximo é " + max + " imagens."); render(); return; }

      // Enquanto reduz, não deixa escolher mais (nem pelo teclado).
      input.disabled = true;
      field.classList.add("is-busy");
      busy = Promise.all(picked.slice(0, room).map(compressImage)).then(function (files) {
        var tooBig = 0;
        files.forEach(function (file) {
          if (chosenBytes() + file.size > totalMax) { tooBig += 1; return; }
          var entry = { file: file, url: URL.createObjectURL(file) };
          chosen.push(entry);
          addThumb(entry);
        });
        syncInput();
        var notes = [];
        if (left) notes.push(leftOut(left) + ": o máximo é " + max + " imagens");
        if (tooBig) notes.push(leftOut(tooBig) + " por deixar o envio grande demais. Salve e anexe depois, editando a despesa");
        say(notes.join(". ") + (notes.length ? "." : ""));
        render();
      }).finally(function () {
        busy = null;
        input.disabled = false;
        field.classList.remove("is-busy");
      });
    });

    field.addEventListener("change", function (event) {
      var box = event.target;
      if (box.name !== "remove_attachments") return;
      // Desfazer a remoção não pode passar do limite (a vaga já foi usada por uma nova).
      if (!box.checked && keptSaved() + chosen.length > max) {
        box.checked = true;
        say("Para manter esta imagem, tire antes uma das novas.");
      } else {
        say("");
      }
      render();
    });

    // Se a pessoa salvar enquanto a imagem ainda está sendo reduzida, espera
    // acabar e envia uma vez só, mesmo que o botão seja tocado de novo.
    form.addEventListener("submit", function (event) {
      if (!busy) return;
      event.preventDefault();
      if (submitQueued) return;
      submitQueued = true;
      var submitter = event.submitter;
      busy.then(function () {
        submitQueued = false;
        form.requestSubmit(submitter);
      });
    });

    render();
  }

  function setupExpenseForm(form) {
    var amountInput = form.querySelector("#amount");
    var submit = form.querySelector("[data-expense-submit]");
    var multiPayer = form.querySelector("#multi_payer");
    var payerSelect = form.querySelector("#paid_by");

    // Mesmas regras do servidor (views.py): em valores o ponto é milhar
    // ("1.234,56"); em porcentagem o ponto é decimal ("60.5").
    function parse(v) {
      var s = String(v || "").replace(/\s/g, "").replace(/\./g, "").replace(",", ".");
      var n = parseFloat(s);
      return isNaN(n) ? 0 : n;
    }
    function parsePct(v) {
      var n = parseFloat(String(v || "").replace(/\s/g, "").replace(",", "."));
      return isNaN(n) ? 0 : n;
    }
    function cents(n) { return Math.round(n * 100); }
    function brl(n) {
      var fixed = Math.abs(n).toFixed(2).split(".");
      return "R$ " + fixed[0].replace(/\B(?=(\d{3})+(?!\d))/g, ".") + "," + fixed[1];
    }
    function pct(n) { return String(Math.round(n * 100) / 100).replace(".", ","); }
    function all(root, sel) { return Array.prototype.slice.call(root.querySelectorAll(sel)); }

    // Um quadro de partes: "split" (quem consumiu) ou "pay" (quem pagou).
    function makeArea(box) {
      var kind = box.dataset.shareArea;
      var methodName = kind === "pay" ? "pay_method" : "split_method";
      var valueInputs = all(box, ".split-input-value");
      var percInputs = all(box, ".split-input-perc");
      var eqCells = all(box, "[data-eq-share]");
      var pcCells = all(box, "[data-pc-amount]");
      var checks = all(box, 'input[type="checkbox"]');
      var statusMsg = box.querySelector("[data-split-msg]");
      var statusText = box.querySelector("[data-split-text]");
      var statusProgress = box.querySelector("[data-split-progress]");
      var bar = box.querySelector("[data-split-bar]");
      var okIcon = box.querySelector("[data-split-ok]");
      var badIcon = box.querySelector("[data-split-bad]");
      var toggleAll = box.querySelector("[data-split-toggle-all]");
      var area = { kind: kind, ok: true, blocking: false };

      if (toggleAll) {
        toggleAll.hidden = false;
        toggleAll.addEventListener("click", function () {
          var allOn = checks.every(function (c) { return c.checked; });
          checks.forEach(function (c) { c.checked = !allOn; });
          renderAll();
        });
      }

      function method() {
        var checked = form.querySelector('input[name="' + methodName + '"]:checked');
        return checked ? checked.value : "EQUAL";
      }

      area.render = function (total) {
        var m = method();
        var ok = true, text, progress, width = 100;

        // Sem caixinhas (página antiga em cache), todo mundo entra.
        var count = checks.length
          ? checks.filter(function (c) { return c.checked; }).length
          : eqCells.length;
        var share = count ? total / count : 0;
        eqCells.forEach(function (cell, i) {
          var inIt = !checks.length || (checks[i] && checks[i].checked);
          cell.textContent = inIt ? brl(share) : (kind === "pay" ? "não pagou" : "fora");
          cell.classList.toggle("is-out", !inIt);
        });
        if (toggleAll) {
          toggleAll.textContent = checks.every(function (c) { return c.checked; }) ? "Desmarcar todos" : "Marcar todos";
        }
        pcCells.forEach(function (cell, i) {
          cell.textContent = "= " + brl(total * parsePct(percInputs[i] && percInputs[i].value) / 100);
        });

        if (m === "UNEQUAL_VALUE") {
          var sum = valueInputs.reduce(function (a, el) { return a + parse(el.value); }, 0);
          var diff = cents(total) - cents(sum);
          ok = diff === 0 && total > 0;
          text = ok ? "Fechou certinho" : (diff > 0 ? "Faltam " + brl(diff / 100) : "Passou " + brl(-diff / 100) + " do total");
          progress = brl(sum) + " de " + brl(total);
          width = total > 0 ? Math.min(100, sum / total * 100) : 0;
          if (diff < 0) width = 100;
        } else if (m === "UNEQUAL_PERCENTAGE") {
          var psum = percInputs.reduce(function (a, el) { return a + parsePct(el.value); }, 0);
          var pdiff = cents(100) - cents(psum);
          ok = pdiff === 0 && total > 0;
          text = ok ? "Fechou 100%" : (pdiff > 0 ? "Faltam " + pct(pdiff / 100) + "%" : "Passou " + pct(-pdiff / 100) + "% de 100");
          progress = pct(psum) + "% de 100%";
          width = pdiff < 0 ? 100 : Math.min(100, psum);
        } else {
          ok = total > 0 && count > 0;
          if (kind === "pay") {
            if (count === 0) text = "Marque quem pagou";
            else if (count === 1) text = "Só 1 pessoa pagou";
            else text = "Pago igualmente por " + count + " pessoas";
          } else {
            if (count === 0) text = "Marque quem entra na divisão";
            else if (count === 1) text = "Fica tudo com 1 pessoa";
            else text = "Dividido igualmente entre " + count + " pessoas";
          }
          progress = count > 1 ? brl(share) + " cada" : brl(total);
          width = count ? 100 : 0;
        }

        statusText.textContent = text;
        statusProgress.textContent = progress;
        statusMsg.classList.toggle("is-bad", !ok);
        bar.classList.toggle("is-bad", !ok);
        bar.firstElementChild.style.width = width + "%";
        okIcon.hidden = !ok;
        badIcon.hidden = ok;
        // Com valor zerado no modo Igual, deixa o navegador avisar do campo vazio.
        area.blocking = !ok && (m !== "EQUAL" || count === 0);
      };

      // Com 2 pessoas, preencher uma parte completa a outra (como já era antes).
      function complement(inputs, totalFn, decimals, parser) {
        inputs.forEach(function (input) {
          input.addEventListener("input", function () {
            if (inputs.length === 2) {
              var other = inputs[0] === input ? inputs[1] : inputs[0];
              var rest = Math.max(0, totalFn() - parser(input.value));
              other.value = rest.toFixed(decimals).replace(".", ",");
            }
            renderAll();
          });
        });
      }
      complement(valueInputs, function () { return parse(amountInput.value); }, 2, parse);
      complement(percInputs, function () { return 100; }, 1, parsePct);
      valueInputs.concat(percInputs).forEach(function (el) { el.addEventListener("change", renderAll); });

      return area;
    }

    var areas = all(form, "[data-share-area]").map(makeArea);

    // Ao ligar "mais de uma pessoa", já marca quem estava escolhido no select.
    if (multiPayer) {
      multiPayer.addEventListener("change", function () {
        if (!multiPayer.checked || !payerSelect || !payerSelect.value) return;
        var boxes = all(form, 'input[name="payer_include"]');
        if (boxes.some(function (c) { return c.checked; })) return;
        boxes.forEach(function (c) { if (c.value === payerSelect.value) c.checked = true; });
        renderAll();
      });
    }

    function renderAll() {
      var total = parse(amountInput.value);
      var multi = multiPayer && multiPayer.checked;
      var blocked = false;
      areas.forEach(function (area) {
        area.render(total);
        // O quadro de pagamento só conta quando "mais de uma pessoa" está ligado.
        if (area.kind !== "pay" || multi) blocked = blocked || area.blocking;
      });
      if (payerSelect) payerSelect.required = !multi;
      if (submit) submit.disabled = blocked;
    }

    amountInput.addEventListener("input", renderAll);
    // "change" cobre preenchimento automático, colar e valores definidos por script.
    // Fica em cada campo também: um "change" disparado por script não sobe até o form.
    form.addEventListener("change", renderAll);
    amountInput.addEventListener("change", renderAll);
    renderAll();
  }
})();
