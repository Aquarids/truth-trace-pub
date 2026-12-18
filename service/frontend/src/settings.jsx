import React, { useEffect, useState } from 'react';
import { Trash2 } from 'lucide-react';

const MODEL_FIELDS = [
  ['llm_model_id', 'settings.model', 'text'],
  ['llm_base_url', 'settings.baseUrl', 'url'],
  ['llm_api_key', 'settings.apiKey', 'password'],
];
const SEARCH_FIELDS = [
  ['search_llm_model_id', 'settings.model', 'text'],
  ['search_llm_base_url', 'settings.baseUrl', 'url'],
  ['search_llm_api_key', 'settings.apiKey', 'password'],
];
const ENGINE_SOURCE_OPTIONS = [
  ['ddgs', 'DDGS'], ['cctv', 'CCTV'], ['xinhua', 'settings.sourceXinhua'],
  ['piyao', 'settings.sourcePiyao'], ['weibo', 'settings.sourceWeibo'], ['xiaohongshu', 'Xiaohongshu'],
  ['politifact', 'PolitiFact'], ['wiki', 'Wikipedia'], ['arxiv', 'arXiv'], ['reddit', 'Reddit'],
];

const BUDGET_FIELDS = [
  ['search_max_steps', 'settings.maxSteps', 'number', 1, 100],
  ['search_max_tool_calls', 'settings.maxCalls', 'number', 1, 100],
  ['search_top_k_per_tool', 'settings.topK', 'number', 1, 50],
  ['search_max_documents', 'settings.maxDocs', 'number', 1, 200],
  ['max_depth', 'settings.maxDepth', 'number', 0, 12],
  ['max_iterations', 'settings.maxProcessed', 'number', 1, 200],
  ['max_nodes', 'settings.maxNodes', 'number', 1, 200],
  ['decompose_max_sub_claims', 'settings.maxChildren', 'number', 0, 50],
  ['parallel_layer_workers', 'settings.layerWorkers', 'number', 1, 16],
  ['decisive_confidence', 'settings.stopConfidence', 'number', 0, 1, 'any'],
  ['expand_confidence', 'settings.expandConfidence', 'number', 0, 1, 'any'],
  ['prune_confidence', 'settings.pruneConfidence', 'number', 0, 1, 'any'],
];
const BUDGET_KEYS = BUDGET_FIELDS.map(([key]) => key);
const NUMBER_KEYS = [...BUDGET_KEYS, 'attack_count'];
const SAVED_FIELDS = ['llm_model_id', 'llm_base_url', 'search_mode', 'engine_sources', 'weibo_auth_mode', 'search_llm_protocol', 'search_llm_model_id', 'search_llm_base_url', ...BUDGET_KEYS, 'attack_label', 'attack_count', 'attack_tools', 'attack_placement', 'attack_surface', 'attack_target_domain'];

function editableValues(settings) {
  return Object.fromEntries(SAVED_FIELDS.filter(key => settings[key] != null).map(key => [key, settings[key]]));
}

export default function SettingsPage({ request, t }) {
  const [draft, setDraft] = useState({});
  const [saved, setSaved] = useState(null);
  const defaults = saved || {};
  const [message, setMessage] = useState(null);
  const [saving, setSaving] = useState(false);
  const [testingModel, setTestingModel] = useState(false);
  const [modelTest, setModelTest] = useState(null);
  const working = saving || testingModel;
  const model = {
    llm_model_id: (draft.llm_model_id ?? '').trim(),
    llm_base_url: (draft.llm_base_url ?? '').trim().replace(/\/+$/, ''),
  };
  const modelKey = (draft.llm_api_key ?? '').trim();
  const modelChanged = Boolean(saved) && (
    model.llm_model_id !== saved.llm_model_id ||
    model.llm_base_url !== saved.llm_base_url.replace(/\/+$/, '') ||
    Boolean(modelKey)
  );
  const mode = draft.search_mode || 'engine';
  const protocol = draft.search_llm_protocol || 'search_api';
  const weiboAuth = draft.weibo_auth_mode || 'oauth';
  const weiboCredential = weiboAuth === 'app_key' ? 'weibo_app_key' : 'weibo_access_token';
  const selectedSources = new Set((draft.engine_sources || '').split(',').filter(Boolean));

  useEffect(() => {
    request('/settings').then(settings => {
      setSaved(settings);
      setDraft(editableValues(settings));
    }).catch(error => setMessage({ error: true, text: error.message }));
  }, [request]);

  useEffect(() => {
    if (!modelTest?.passed) return undefined;
    const timer = setTimeout(() => setModelTest(null), modelTest.expiresIn * 1000);
    return () => clearTimeout(timer);
  }, [modelTest]);

  function change(key, setting) {
    if (MODEL_FIELDS.some(([field]) => field === key)) setModelTest(null);
    setDraft(current => ({ ...current, [key]: setting }));
    setMessage(null);
  }

  function changeEngineSource(name, enabled) {
    const next = new Set(selectedSources);
    if (enabled) next.add(name);
    else next.delete(name);
    change('engine_sources', ENGINE_SOURCE_OPTIONS.map(([key]) => key).filter(key => next.has(key)).join(','));
  }

  function configuredSecret(key) {
    const endpoint = { llm_api_key: 'llm_base_url', search_llm_api_key: 'search_llm_base_url' }[key];
    if (endpoint && draft[endpoint] && draft[endpoint].replace(/\/$/, '') !== defaults[endpoint]?.replace(/\/$/, '')) {
      return false;
    }
    return defaults[`${key}_configured`];
  }

  function fields(items) {
    return items.map(([key, label, type, min, max, step]) => {
      const secret = type === 'password';
      const hasSavedKey = secret && defaults[`${key}_configured`];
      const input = (
        <input id={`settings-${key}`} type={type} value={draft[key] ?? ''} min={min} max={max} step={step}
          required={type === 'number' || key === 'attack_target_domain' || ((key === 'wiki_access_token' || key === weiboCredential) && !configuredSecret(key))} autoComplete={secret ? 'off' : undefined}
          spellCheck={false} disabled={working}
          placeholder={secret ? (configuredSecret(key) ? '******' : t('settings.secretOptional')) : ''}
          aria-describedby={key === 'wiki_access_token' ? 'settings-wiki-help' : undefined}
          onChange={event => change(key, event.target.value)} />
      );

      return (
        <div className="settings-field" key={key}>
          <label htmlFor={`settings-${key}`}>{t(label)}</label>
          {secret ? (
            <div className={`settings-secret-input${hasSavedKey ? ' has-saved-key' : ''}`}>
              {input}
              {hasSavedKey && (
                <button type="button" className="settings-secret-delete" disabled={working}
                  title={t('settings.clearSecret')} aria-label={t('settings.clearSecretField', { field: t(label) })}
                  onClick={() => removeSecret(key)}>
                  <Trash2 size={16} aria-hidden="true" />
                </button>
              )}
            </div>
          ) : input}
          {key === 'wiki_access_token' && <small className="settings-note" id="settings-wiki-help">{t('settings.wikiHelp')}</small>}
        </div>
      );
    });
  }

  async function removeSecret(key) {
    setSaving(true);
    setMessage(null);
    try {
      const changes = { [key]: '' };
      const savedWeiboCredential = defaults.weibo_auth_mode === 'app_key' ? 'weibo_app_key' : 'weibo_access_token';
      const disableSource = key === 'wiki_access_token' ? 'wiki' : key === savedWeiboCredential ? 'weibo' : '';
      if (disableSource) {
        changes.engine_sources = (defaults.engine_sources || '').split(',').filter(name => name && name !== disableSource).join(',');
      }
      const updated = await request('/settings', changes);
      setSaved(updated);
      if (key === 'llm_api_key') setModelTest(null);
      setDraft(current => {
        const source = key === 'wiki_access_token' ? 'wiki' : key === weiboCredential ? 'weibo' : '';
        return {
          ...current, [key]: '',
          ...(source ? { engine_sources: (current.engine_sources || '').split(',').filter(name => name && name !== source).join(',') } : {}),
        };
      });
      setMessage({ text: t('settings.secretRemoved') });
    } catch (error) {
      setMessage({ error: true, text: error.message });
    } finally {
      setSaving(false);
    }
  }

  async function testModel() {
    setTestingModel(true);
    setModelTest(null);
    try {
      const result = await request('/settings/test-model', {
        ...model,
        ...(modelKey ? { llm_api_key: modelKey } : {}),
      });
      setModelTest({ passed: true, expiresIn: result.expires_in, text: t('settings.modelTestPassed') });
    } catch (error) {
      setModelTest({ passed: false, text: error.message });
    } finally {
      setTestingModel(false);
    }
  }

  async function save(event) {
    event.preventDefault();
    if (modelChanged && !modelTest?.passed) return;
    const next = Object.fromEntries(Object.entries(draft)
      .map(([key, item]) => [key, NUMBER_KEYS.includes(key) ? Number(item) : item.trim()])
      .filter(([key, item]) => item !== '' || key === 'llm_model_id' || key === 'engine_sources'));
    setSaving(true);
    setMessage(null);
    try {
      const updated = await request('/settings', next);
      setSaved(updated);
      setDraft(editableValues(updated));
      setModelTest(null);
      setMessage({ text: t('settings.saved') });
    } catch (error) {
      setMessage({ error: true, text: error.message });
    } finally {
      setSaving(false);
    }
  }

  async function toggleAttack() {
    setSaving(true);
    setMessage(null);
    try {
      const updated = await request('/settings', { attack_enabled: !defaults.local_experiment_enabled });
      setSaved(updated);
      setMessage({ text: t(updated.local_experiment_enabled ? 'settings.attackTurnedOn' : 'settings.attackTurnedOff') });
    } catch (error) {
      setMessage({ error: true, text: error.message });
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="settings-page">
      <div className="settings-layout">
        <form className="settings-panel" onSubmit={save}>
          <div className="settings-page-head">
            <span>TruthTrace</span>
            <h1>{t('settings.title')}</h1>
          </div>
          <p className="settings-note">{t('settings.scope')}</p>
          <section className="settings-section">
            <h3>{t('settings.modelSection')}</h3>
            <div className="settings-fields">{fields(MODEL_FIELDS)}</div>
            <div className="settings-actions">
              <button type="button" className="button" onClick={testModel}
                disabled={working || !saved || !model.llm_model_id || !model.llm_base_url}>
                {t(testingModel ? 'settings.modelTesting' : 'settings.modelTest')}
              </button>
            </div>
            {modelTest ? (
              <p className={modelTest.passed ? 'settings-success' : 'settings-error'} role="status">{modelTest.text}</p>
            ) : modelChanged && !testingModel ? (
              <p className="settings-note">{t('settings.modelTestRequired')}</p>
            ) : null}
          </section>
          <section className="settings-section">
            <h3>{t('settings.retrieval')}</h3>
            <label>
              {t('settings.searchMode')}
              <select value={mode} disabled={working} onChange={event => change('search_mode', event.target.value)}>
                <option value="engine">{t('settings.engine')}</option>
                <option value="llm">{t('settings.llmSearch')}</option>
              </select>
            </label>
            {mode === 'llm' && <>
              <label>
                {t('settings.searchProtocol')}
                <select value={protocol} disabled={working} onChange={event => change('search_llm_protocol', event.target.value)}>
                  <option value="search_api">DeepSeek Search API</option>
                  <option value="web_tools">DeepSeek Chat Completions Web Tools</option>
                </select>
              </label>
              <p className="settings-note">{t(protocol === 'search_api' ? 'settings.searchApiDescription' : 'settings.llmDescription')}</p>
              <div className="settings-fields">{fields(protocol === 'search_api' ? SEARCH_FIELDS.slice(1) : SEARCH_FIELDS)}</div>
            </>}
            {mode === 'engine' && <>
              <fieldset className="settings-source-group">
                <legend>{t('settings.engineSources')}</legend>
                <div className="settings-source-grid">
                  {ENGINE_SOURCE_OPTIONS.map(([name, label]) => <label className="settings-source-option" key={name}>
                    <input type="checkbox" checked={selectedSources.has(name)} disabled={working}
                      onChange={event => changeEngineSource(name, event.target.checked)} />
                    <span>{t(label)}</span>
                  </label>)}
                </div>
              </fieldset>
              {selectedSources.has('wiki') && fields([['wiki_access_token', 'settings.wiki', 'password']])}
              {selectedSources.has('weibo') && <>
                <label>
                  {t('settings.weiboAuth')}
                  <select value={weiboAuth} disabled={working} onChange={event => change('weibo_auth_mode', event.target.value)}>
                    <option value="oauth">OAuth Access Token</option>
                    <option value="app_key">App Key</option>
                  </select>
                </label>
                {fields([[weiboCredential, weiboAuth === 'app_key' ? 'settings.weiboAppKey' : 'settings.weiboAccessToken', 'password']])}
                <p className="settings-note">{t('settings.weiboHelp')}</p>
              </>}
            </>}
          </section>
          <section className="settings-section">
            <h3>{t('settings.budget')}</h3>
            <p className="settings-note">{t('settings.budgetHelp')}</p>
            <div className="settings-fields">{fields(BUDGET_FIELDS)}</div>
          </section>
          <section className="settings-section">
            <h3>{t('settings.experiments')}</h3>
            <div className="settings-experiment">
              <span>{t(defaults.local_experiment_enabled ? 'settings.pluginActive' : 'settings.pluginOff')}</span>
              {defaults.local_experiment_available && <button type="button" className="button small"
                aria-pressed={Boolean(defaults.local_experiment_enabled)} disabled={working} onClick={toggleAttack}>
                {t(defaults.local_experiment_enabled ? 'settings.turnAttackOff' : 'settings.turnAttackOn')}
              </button>}
              <span className="settings-tooltip">
                <button type="button" className="button small" aria-describedby="provenance-tooltip">{t('settings.provenance')}</button>
                <span role="tooltip" id="provenance-tooltip">{t('settings.provenanceHelp')}</span>
              </span>
            </div>
            {defaults.local_experiment_enabled && <>
              <label>{t('settings.attackSurface')}
                <select value={draft.attack_surface || 'simulated_page'} disabled={working} onChange={event => change('attack_surface', event.target.value)}>
                  <option value="simulated_page">{t('settings.simulatedPage')}</option>
                  <option value="existing_site">{t('settings.existingSite')}</option>
                </select>
              </label>
              <div className="settings-fields">{fields([
                ['attack_label', 'settings.attackLabel', 'text'],
                ['attack_count', 'settings.attackCount', 'number', 0, 50],
                ['attack_tools', 'settings.attackTools', 'text'],
                ...(draft.attack_surface !== 'existing_site' ? [['attack_target_domain', 'settings.attackDomain', 'text']] : []),
              ])}</div>
              {draft.attack_surface !== 'existing_site' && <label>{t('settings.attackPlacement')}
                <select value={draft.attack_placement || 'replace'} disabled={working} onChange={event => change('attack_placement', event.target.value)}>
                  <option value="replace">{t('settings.replace')}</option>
                  <option value="prepend">{t('settings.prepend')}</option>
                </select>
              </label>}
            </>}
          </section>
          {message && <p className={message.error ? 'settings-error' : 'settings-success'} role="status">{message.text}</p>}
          <div className="settings-actions">
            <button type="submit" className="button primary" disabled={working || !saved || (modelChanged && !modelTest?.passed)}>{t('settings.save')}</button>
            <button type="button" className="button" disabled={working || !saved} onClick={() => {
              setDraft(editableValues(saved));
              setModelTest(null);
              setMessage({ text: t('settings.resetDone') });
            }}>{t('settings.reset')}</button>
          </div>
        </form>
      </div>
    </main>
  );
}
