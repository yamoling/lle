use super::{Literal, VarKey, VarPool};
use crate::AgentId;
use marlcoop::blocking::{Key, Pool};
impl Pool for VarPool {
    fn lookup(&self, key: Key) -> Option<Literal> {
        self.get(&key.into())
    }
    fn allocate(&mut self, key: Key) -> Literal {
        self.id(key.into())
    }
    fn aux(&mut self) -> Literal {
        self.aux()
    }
    fn help_variables_for_pair(
        &self,
        helper: AgentId,
        beneficiary: AgentId,
        horizon: usize,
    ) -> Vec<Literal> {
        self.help_variables_for_pair(helper, beneficiary, horizon)
    }
    fn beneficiary_variables(&self, beneficiary: AgentId, horizon: usize) -> Vec<Literal> {
        self.beneficiary_variables(beneficiary, horizon)
    }
    fn helper_variables(&self, helper: AgentId, horizon: usize) -> Vec<Literal> {
        self.helper_variables(helper, horizon)
    }
}
impl From<Key> for VarKey {
    fn from(key: Key) -> Self {
        match key {
            Key::Help {
                helper,
                beneficiary,
                t,
            } => Self::Help {
                helper,
                beneficiary,
                t,
            },
            Key::PairwiseHelp {
                helper,
                beneficiary,
                horizon,
            } => Self::PairwiseHelp {
                helper,
                beneficiary,
                horizon,
            },
            Key::IsHelped {
                beneficiary,
                horizon,
            } => Self::IsHelped {
                beneficiary,
                horizon,
            },
            Key::ProvidesHelp { helper, horizon } => Self::ProvidesHelp { helper, horizon },
            Key::Asymmetric { horizon } => Self::Asymmetric { horizon },
            Key::SequenceProgress {
                length,
                pattern,
                prefix_len,
                t,
            } => Self::SequenceProgress {
                length,
                pattern,
                prefix_len,
                t,
            },
            Key::InterdependenceProgress {
                order,
                pattern,
                prefix_len,
                t,
            } => Self::InterdependenceProgress {
                order,
                pattern,
                prefix_len,
                t,
            },
        }
    }
}
