import React, { useState } from 'react';
import { privateAxios } from '../api/axios';

const formatFCFA = (amount) => {
  if (amount === null || amount === undefined) return 'N/A';
  return new Intl.NumberFormat('fr-FR', {
    style: 'currency',
    currency: 'XOF',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(amount);
};

const formatKWH = (amount) => {
  if (amount === null || amount === undefined) return 'N/A';
  return (
    parseFloat(amount).toLocaleString('fr-FR', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }) + ' kWh'
  );
};

function Simulation() {
  const [montant, setMontant] = useState('');
  const [resultat, setResultat] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    setResultat(null);

    const montantValue = parseFloat(montant);
    if (Number.isNaN(montantValue) || montantValue < 100) {
      setError('Le montant minimum est de 100 F CFA.');
      setLoading(false);
      return;
    }

    try {
      const response = await privateAxios.post('/simulation/', {
        montant_fcfa: montantValue,
      });
      setResultat(response.data);
    } catch (err) {
      const data = err.response?.data;
      const errMsg =
        data?.error ||
        data?.montant_fcfa?.[0] ||
        data?.non_field_errors?.[0] ||
        'Erreur inconnue lors de la simulation.';
      setError(errMsg);
    } finally {
      setLoading(false);
    }
  };

  const kwhObtenus = resultat?.kwh_total_obtenus;
  const prixMoyenHT =
    kwhObtenus > 0
      ? resultat.repartition.achat_energie_ht_total / kwhObtenus
      : null;

  return (
    <div className="card simulation-card">
      <h2>Simuler votre Achat d&apos;Électricité</h2>
      <form onSubmit={handleSubmit}>
        <input
          type="number"
          value={montant}
          onChange={(e) => setMontant(e.target.value)}
          placeholder="Montant en FCFA à recharger (min 100)"
          min="100"
          step="0.01"
          required
        />
        <button type="submit" disabled={loading} className="primary-button">
          {loading ? 'Simulation en cours...' : "Simuler l'Achat"}
        </button>
      </form>

      {error && <p className="error-message">{error}</p>}

      {resultat && (
        <div className="resultat">
          <h3>Achat simulé avec succès</h3>

          <p className="resultat-kwh">
            Énergie obtenue : <strong>{formatKWH(kwhObtenus)}</strong>
          </p>

          <h4>
            Détail de la répartition des{' '}
            {formatFCFA(resultat.repartition.montant_saisi_valide)} :
          </h4>
          <ul>
            <li>Redevance fixe : {formatFCFA(resultat.repartition.redevance)}</li>
            <li>
              Taxe communale : {formatFCFA(resultat.repartition.taxe_communale)}
            </li>
            <li>
              TVA ({resultat.taux_tva}%) : {formatFCFA(resultat.repartition.tva)}
            </li>
            <li>
              Achat énergie HT :{' '}
              {formatFCFA(resultat.repartition.achat_energie_ht_total)}
            </li>
          </ul>
          <hr style={{ margin: '10px 0' }} />
          <p>
            Total coût des kWh :{' '}
            {formatFCFA(resultat.repartition.achat_energie_ht_total)}
          </p>
          <p style={{ marginTop: '5px', color: '#0056b3' }}>
            {prixMoyenHT !== null
              ? `* Prix moyen HT : ${formatFCFA(prixMoyenHT)} / kWh *`
              : '* Prix moyen non applicable *'}
          </p>

          <h4
            style={{
              marginTop: '20px',
              borderBottom: '1px solid #ccc',
              paddingBottom: '5px',
            }}
          >
            Décomposition par tranche tarifaire
          </h4>
          <ul className="tranche-list" style={{ paddingLeft: '20px' }}>
            {resultat.tranches_details.map((tranche, index) => (
              <li
                key={index}
                style={{ marginBottom: '10px', listStyleType: 'disc' }}
              >
                <strong>{tranche.tranche_nom}</strong>
                <br />
                <span>- Volume : {formatKWH(tranche.kwh_dans_tranche)}</span>
                <br />
                <span>
                  - Prix unitaire HT : {formatFCFA(tranche.prix_unitaire_kwh)} / kWh
                </span>
                <br />
                <span style={{ fontWeight: 'bold' }}>
                  - Coût total HT : {formatFCFA(tranche.cout_ht_tranche)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export default Simulation;
