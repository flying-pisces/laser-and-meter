from dataclasses import dataclass, field
import numpy as np
import json


@dataclass
class Icicle:
    labels: list[str] = field(default_factory=list)
    vals: list[str] = field(default_factory=list)
    parents: list[str] = field(default_factory=list)

    def __add__(self, other: "Icicle"):
        return Icicle(
            labels=self.labels + other.labels,
            vals=self.vals + other.vals,
            parents=self.parents + other.parents
        )


@dataclass
class AdditionTree:
    label: str
    total: float = 0
    subtrees: list["AdditionTree"] = field(default_factory=list)

    @property
    def icicle(self):
        return loss_tree_to_icicle(self)

    @property
    def listify(self):
        return AdditionTree(
            self.label,
            self.total if np.isscalar(self.total) else list(self.total),
            [s.listify for s in self.subtrees]
        )

    def items(self):
        return {
            st.label: st.total for st in self.subtrees
        }.items()

    @classmethod
    def combine_trees(cls, label: str, tree_list: list["AdditionTree"]):
        return cls(
            label,
            sum([t.total for t in tree_list]),
            tree_list
        )

    @classmethod
    def from_dict(cls, loss_tree_dict: dict):
        total = loss_tree_dict['total']
        return AdditionTree(
            loss_tree_dict['label'],
            np.array(total) if isinstance(total, list) else total,
            [AdditionTree.from_dict(t) for t in loss_tree_dict['subtrees']],
        )

    @property
    def st_dict(self):
        return {st.label: st for st in self.subtrees}

    def select_index(self, loss_index: int):
        return AdditionTree(
            self.label,
            self.total if np.isscalar(self.total) else self.total[loss_index],
            [t.select_index(loss_index) for t in self.subtrees],
        )

    @classmethod
    def from_json_str(cls, loss_tree_json: str):
        return cls.from_dict(json.loads(loss_tree_json))

    def relabel(self, new_label):
        return AdditionTree(
            new_label,
            self.total,
            self.subtrees
        )

    def flat_dict(self, prefix: str = ''):
        character = ':' if ':' not in prefix else '.'
        label = f'{prefix}{character}{self.label}' if prefix else self.label
        final_dict = {label: np.array(self.total).tolist()}
        for st in self.subtrees:
            final_dict |= st.flat_dict(label)
        return final_dict


def get_loss_tree(label: str, tree: dict):
    if not isinstance(tree, dict):
        return AdditionTree(label, tree, [])
    else:
        trees = [get_loss_tree(k, v) for k, v in tree.items()]
        return AdditionTree(
            label,
            total=sum([t.total for t in trees], 0),
            subtrees=trees
        )


def loss_tree_to_icicle(loss_tree: AdditionTree, parent: str = "") -> Icicle:
    icicle: Icicle = sum(
        [loss_tree_to_icicle(tree, loss_tree.label)
         for tree in loss_tree.subtrees],
        Icicle([loss_tree.label], [loss_tree.total], [parent])
    )
    return icicle
