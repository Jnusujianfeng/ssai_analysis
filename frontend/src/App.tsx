import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import AppLayout from './components/common/AppLayout';
import Dashboard from './pages/Dashboard';
import DataSourceList from './pages/DataSourceList';
import AnalysisJobs from './pages/AnalysisJobs';
import ReportList from './pages/ReportList';
import ReportBuilder from './pages/ReportBuilder';
import LogBrowser from './pages/LogBrowser';

const App: React.FC = () => {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/data-sources" element={<DataSourceList />} />
        <Route path="/analysis" element={<AnalysisJobs />} />
        <Route path="/reports" element={<ReportList />} />
        <Route path="/reports/builder" element={<ReportBuilder />} />
        <Route path="/logs" element={<LogBrowser />} />
      </Route>
    </Routes>
  );
};

export default App;
