const { chromium } = require("@playwright/test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

async function testUpload() {
  const web = "http://127.0.0.1:" + process.env.STRATE_TEST_WEB_PORT;
  const api = "http://127.0.0.1:" + process.env.STRATE_TEST_API_PORT;
  const destination = process.env.STRATE_TEST_API;
  if (!destination) throw new Error("Lancer ce test avec scripts/test_ui.py.");
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext();
  const page = await context.newPage();
  try {
    page.setDefaultTimeout(20000);
    // Only change the API address. Uploads, persistence, retrieval and HTTP responses are real.
    await page.context().route(api + "/**", (route) => {
      const target = new URL(route.request().url());
      return route.continue({
        url: destination + target.pathname + target.search,
      });
    });
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(web);
    await page.getByRole("heading", { name: "Connexion" }).waitFor();
    await page.screenshot({ path: "../.runtime/access.png" });
    await page.setViewportSize({ width: 375, height: 812 });
    await page.getByRole("button", { name: "Créer un compte" }).click();
    await page.getByText("Récupérer la bibliothèque existante").click();
    assert.ok(
      await page.evaluate(() => document.body.scrollWidth <= innerWidth),
    );
    await page.screenshot({ path: "../.runtime/mobile.png", fullPage: true });
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.getByLabel("Nom", { exact: true }).fill("Camille");
    await page.getByLabel("Adresse e-mail").fill("camille@example.org");
    await page.locator("#password").fill("Compte-test-2026");
    await page.getByRole("button", { name: "Créer mon compte" }).click();
    if (process.env.STRATE_TEST_ONBOARDING === "1") {
      const input = page.getByLabel("Clé API personnelle Google AI Studio");
      const save = page.getByRole("button", {
        name: "Vérifier et enregistrer",
      });
      await page.getByRole("heading", { name: "Google AI Studio" }).waitFor();
      await input.waitFor();
      assert.ok(await save.isDisabled());
      await input.fill("invalid");
      await save.click();
      await page.getByRole("alert").waitFor();
      await input.fill("demo-credential");
      await save.click();
      await page
        .getByRole("navigation")
        .getByRole("button", { name: "Paramètres" })
        .click();
      const provider = page.getByRole("combobox", { name: "Fournisseur" });
      await provider.waitFor();
      assert.equal(await provider.inputValue(), "gemini");
      assert.equal(
        await provider.locator("option:checked").innerText(),
        "Google AI Studio",
      );
      await provider.selectOption("anthropic");
      await page.getByLabel(/Clé API personnelle/).waitFor();
      await page.getByText(/La recherche reste assurée/).waitFor();
      await provider.selectOption("openai");
      await page.getByText(/La recherche reste assurée/).waitFor();
      await provider.selectOption("local");
      await page.getByRole("button", { name: "Enregistrer le modèle" }).click();
      await page.getByText(/Actif · Extraction/).waitFor();
      await page.reload();
      await page.getByText(/Actif · Extraction/).waitFor();
      await page
        .getByText("Clé personnelle enregistrée", { exact: true })
        .waitFor();
      await page.getByRole("button", { name: "Se déconnecter" }).click();
      await page.getByRole("button", { name: "Créer un compte" }).click();
      await page.getByLabel("Nom", { exact: true }).fill("Alex");
      await page.getByLabel("Adresse e-mail").fill("alex@example.org");
      await page.locator("#password").fill("Compte-test-2026");
      await page.getByRole("button", { name: "Créer mon compte" }).click();
      await input.waitFor();
      assert.equal(await input.inputValue(), "");
      assert.deepEqual(errors, []);
      console.log(
        "Clé personnelle, fournisseur par défaut, changement de modèle et second compte vérifiés.",
      );
      return;
    }
    await page.getByRole("button", { name: "Importer des fichiers" }).click();
    const fixture = path.resolve(
      __dirname,
      "../../examples/Relevé topographique.pdf",
    );
    await page.locator('input[type="file"]').setInputFiles({
      name: "Contrôle de lecture.pdf",
      mimeType: "application/pdf",
      buffer: fs.readFileSync(fixture),
    });
    await page
      .getByRole("button", { name: "Importer (1)", exact: true })
      .click();
    await page.getByRole("link", { name: /Contrôle de lecture/ }).click();
    await page
      .getByLabel("Contenu", { exact: true })
      .fill("La balise azimutale porte le numéro STR-84.");
    await page.screenshot({
      path: "../.runtime/review.png",
      animations: "disabled",
      fullPage: true,
    });
    await page.getByRole("button", { name: "Valider et indexer" }).click();
    await page.getByRole("button", { name: "Modifier le contenu" }).waitFor();
    await page
      .getByRole("navigation")
      .getByRole("button", { name: "Assistant" })
      .click();
    await page
      .getByLabel("Votre question")
      .fill("Quel est le numéro de la balise azimutale ?");
    await page.getByRole("button", { name: "Envoyer la question" }).click();
    await page.getByRole("heading", { name: "Sources citées" }).waitFor();
    assert.match(await page.locator(".claim").first().innerText(), /STR-84/);
    await page.locator(".citations button").first().click();
    assert.ok(
      (
        await page
          .getByRole("link", { name: "Fichier original" })
          .getAttribute("href")
      ).endsWith("#page=1"),
    );
    const logout = page.getByRole("button", { name: "Se déconnecter" });
    const second = await page.context().newPage();
    await second.goto(web);
    await second.getByRole("link", { name: /Contrôle de lecture/ }).waitFor();
    await second.locator(".recharts-surface").first().waitFor();
    await second.screenshot({
      animations: "disabled",
      fullPage: true,
      path: "../.runtime/dashboard.png",
    });
    await second.getByRole("tab", { name: "Par format" }).click();
    await second.getByRole("button", { name: "Mode sombre" }).click();
    await second.screenshot({
      animations: "disabled",
      fullPage: true,
      path: "../.runtime/dark.png",
    });
    await second.keyboard.press("Control+k");
    await second.getByLabel("Nom du fichier").fill("lecture");
    await second
      .getByRole("dialog")
      .getByRole("button", { name: /Contrôle de lecture/ })
      .click();
    await second
      .getByRole("heading", { name: "Contrôle de lecture.pdf" })
      .waitFor();
    await second.setViewportSize({ width: 375, height: 812 });
    await second
      .getByRole("button", { name: "Basculer la navigation" })
      .first()
      .click();
    await second
      .getByRole("navigation")
      .getByRole("button", { name: "Paramètres" })
      .click();
    await second.getByRole("heading", { name: "Connexion MCP" }).waitFor();
    const provider = second.getByRole("combobox", { name: "Fournisseur" });
    await provider.selectOption("ollama");
    await second.getByLabel("Identifiant du modèle").fill("modele-test");
    assert.ok(
      await second
        .getByRole("button", { name: "Tester le modèle" })
        .isEnabled(),
    );
    await provider.selectOption("lmstudio");
    assert.equal(
      await second.getByLabel("Identifiant du modèle").inputValue(),
      "",
    );
    await provider.selectOption("local");
    await second.getByRole("button", { name: "Enregistrer le modèle" }).click();
    await second.getByText("Préférences enregistrées.").waitFor();
    await second.getByRole("button", { name: "Mode clair" }).click();
    await second.screenshot({
      animations: "disabled",
      fullPage: true,
      path: "../.runtime/mobile-settings.png",
    });
    await logout.click();
    await second.getByRole("heading", { name: "Connexion" }).waitFor();
    await second.close();
    await page.getByRole("button", { name: "Créer un compte" }).click();
    await page.getByLabel("Nom", { exact: true }).fill("Alex");
    await page.getByLabel("Adresse e-mail").fill("alex@example.org");
    await page.locator("#password").fill("Compte-test-2026");
    const library = page.waitForResponse((r) =>
      r.url().endsWith("/api/sources"),
    );
    await page.getByRole("button", { name: "Créer mon compte" }).click();
    assert.deepEqual(await (await library).json(), []);
    await page
      .getByRole("navigation")
      .getByRole("button", { name: "Bibliothèque" })
      .click();
    await page
      .getByText("Votre bibliothèque est vide.", { exact: true })
      .waitFor();
    assert.equal(await page.getByText("Contrôle de lecture.pdf").count(), 0);
    await logout.click();
    await page.getByLabel("Adresse e-mail").fill("camille@example.org");
    await page.locator("#password").fill("Compte-test-2026");
    await page.getByRole("button", { name: "Se connecter" }).click();
    await page.getByRole("link", { name: /Contrôle de lecture/ }).waitFor();
    assert.deepEqual(errors, []);
    console.log(
      "Importation, correction, validation, recherche et citation vérifiées dans Chromium.",
    );
  } catch (error) {
    console.error(
      "État de l’interface",
      page.url(),
      (await page.locator("body").innerText()).slice(0, 500),
    );
    throw error;
  } finally {
    await browser.close();
  }
}
testUpload().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
